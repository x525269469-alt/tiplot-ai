const {app, BrowserWindow, dialog, ipcMain, session} = require("electron");
const {spawn} = require("child_process");
const net = require("net");
const path = require("path");
const fs = require("fs");

const base = process.resourcesPath;
const home = process.env.TIPLOT_HOME || path.join(path.dirname(process.execPath), "TiPlotData");
fs.mkdirSync(home, {recursive:true});
app.setPath("userData", path.join(home,"profile"));
app.commandLine.appendSwitch("disable-background-networking");
let backend, win, closing = false;

function freePort() {
  return new Promise((resolve,reject)=>{
    const probe = net.createServer();
    probe.on("error",reject);
    probe.listen(0,"127.0.0.1",()=>{
      const port = probe.address().port;
      probe.close(()=>resolve(port));
    });
  });
}

async function startApp(){
  const port = await freePort();
  const token = require("crypto").randomBytes(32).toString("hex");
  const config = path.join(path.dirname(process.execPath),"api_config.json");
  session.defaultSession.webRequest.onBeforeSendHeaders((req, callback)=>{
    const url = new URL(req.url);
    if (url.protocol==="http:" && ["localhost","127.0.0.1"].includes(url.hostname) && url.port===String(port)) {
      req.requestHeaders["X-TiPlot-Session"]=token;
    }
    callback({requestHeaders:req.requestHeaders});
  });
  backend = spawn(path.join(base,"api","server","server.exe"),
    ["--model",path.join(base,"obj","main.gltf"),"--port",String(port),"--version",app.getVersion()],
    {cwd:home,windowsHide:true,stdio:"ignore",env:{...process.env,TIPLOT_HOME:home,TIPLOT_SESSION:token,TIPLOT_API_CONFIG:config}});
  backend.on("error",fail);
  backend.on("exit",()=>{if(!closing) fail(Error("本地服务已退出，请检查程序目录是否完整、可写。"));});
  session.defaultSession.webRequest.onBeforeRequest((req,callback)=>{
    const url = new URL(req.url);
    const local = ["http:","ws:"].includes(url.protocol) &&
      ["127.0.0.1","localhost"].includes(url.hostname) && url.port===String(port);
    callback({cancel:!local && !["file:","about:","blob:","data:","devtools:"].includes(url.protocol)});
  });
  win = new BrowserWindow({width:1500,height:920,minWidth:860,minHeight:580,
    webPreferences:{preload:path.join(__dirname,"preload.js"),additionalArguments:["--tiplot-port="+port],
      contextIsolation:true,nodeIntegration:false}});
  win.setMenu(null);
  win.webContents.on("will-navigate",event=>event.preventDefault());
  win.webContents.setWindowOpenHandler(({url})=>url==="about:blank" ?
    {action:"allow",overrideBrowserWindowOptions:{autoHideMenuBar:true}} : {action:"deny"});
  await win.loadFile(path.join(__dirname,"../build/index.html"));
}

ipcMain.handle("save-report",async(event,format,markdown)=>{
  if(event.sender!==win.webContents || !["md","pdf"].includes(format)) return false;
  const {canceled,filePath}=await dialog.showSaveDialog(win,{
    title:"保存飞行分析报告",defaultPath:path.join(home,"飞行分析报告."+format),
    filters:[{name:format.toUpperCase(), extensions:[format]}]});
  if(canceled) return false;
  const content=format==="pdf" ? await win.webContents.printToPDF({pageSize:"A4",scale:0.90,printBackground:true}) : markdown;
  await fs.promises.writeFile(filePath,content);
  return true;
});

function fail(err){
  if(closing) return;
  closing=true;
  dialog.showErrorBox("TiPlot AI",err.message);
  app.quit();
}
app.on("before-quit",()=>{closing=true;if(backend)backend.kill();});
app.on("window-all-closed",()=>app.quit());
if(!app.requestSingleInstanceLock()) app.quit();
else {
  app.on("second-instance",()=>{if(win){win.restore();win.focus();}});
  app.whenReady().then(startApp).catch(fail);
}

