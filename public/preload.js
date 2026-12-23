const {contextBridge,ipcRenderer}=require("electron");
const arg=process.argv.find(v=>v.startsWith("--tiplot-port="));
contextBridge.exposeInMainWorld("API_PORT",Number(arg.split("=")[1]));
contextBridge.exposeInMainWorld("saveReport",(format,text)=>ipcRenderer.invoke("save-report",format,text));
