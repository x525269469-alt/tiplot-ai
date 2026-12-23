const {_electron}=require("playwright-core");
const path=require("path"), fs=require("fs"), assert=require("assert");
(async()=>{
  const root=path.resolve(".work/api-edition");
  const mock=await require("./mock_https.cjs")(root);
  const release=path.resolve("dist/TiPlot AI API");
  assert(!JSON.parse(fs.readFileSync(release+"/api_config.json","utf8")).api_key,"Only run with a blank example config");
  const home=fs.mkdtempSync(path.join(root,"ui-"));
  const app=await _electron.launch({executablePath:path.resolve("dist/TiPlot AI API/TiPlot AI API.exe"),
    env:{...process.env,TIPLOT_HOME:home,SSL_CERT_FILE:path.join(root,"dev.pem")},timeout:25000});
  let page;
  try {
    page=await app.firstWindow({timeout:20000});
    page.setDefaultTimeout(18000);
    const errors=[];
    page.on("pageerror",e=>{errors.push(e.message);console.log("error",e.message)});
    page.on("dialog",async d=>{console.log("dialog",d.message());await d.accept()});
    page.on("console",msg=>{if(msg.type()==="error")console.log(msg.text().slice(0,200))});
    await app.evaluate(({dialog},dir)=>{

      dialog.showSaveDialog=async(_,opt)=>({canceled:false,filePath:dir+"/sample."+opt.filters[0].extensions[0]});
    },root);
    await page.locator(".loader-page .connected, .loader-page input[type=file]").first().waitFor({state:"attached"});
    await page.waitForFunction(()=>document.querySelector(".loader-page table")?.innerText.includes("logs"));
    console.log("startup OK");
    const upload=async name=>page.locator("#fileUpload").setInputFiles(path.resolve("examples",name));
    const button=name=>page.getByRole("button",{name,exact:true});
    await page.locator(".ai-open").click();
    await button("AI 设置").click();
    await page.getByLabel("分析方式").selectOption("cloud");
    await page.locator(".ai-settings").screenshot({path:path.join(root,"deepseek.png")});
    await page.getByLabel("Base URL").fill(mock.base);
    await page.getByLabel("Model",{exact:true}).fill("demo-api");
    await page.getByLabel("API Key").fill(mock.key);
    await page.locator(".ai-settings").screenshot({path:path.join(root,"settings.png")});
    await button("测试连接").click();
    await page.getByText(/API 连接成功/).waitFor();
    assert(mock.calls.length===1 && mock.calls[0].length<20);
    await button("保存设置").click();
    await page.getByText(/设置已保存/).waitFor();
    assert(!fs.readFileSync(home+"/analysis.json","utf8").includes(mock.key));
    await button("收起分析").click();
    console.log("HTTPS probe and protected settings OK");
    await upload("demo-synthetic.csv");
    await page.getByText(/模拟接口复盘/).waitFor();
    assert(mock.calls.length===2 && mock.calls[1].includes("19.60"));
    await page.waitForTimeout(1700);
    console.log((await page.evaluate(async()=>await (await fetch("http://127.0.0.1:"+window.API_PORT+"/ai/report")).text())).slice(0,270));
    await page.locator(".ai-panel").waitFor();
    await page.locator(".flight-report").waitFor();
    let text=await page.locator(".flight-report").innerText();
    console.log(text.slice(0,270));
    assert(text.includes("优先核对 24.00") && text.includes("601") && text.includes("24.00 s") && text.includes("19.6"));
    await page.locator(".ai-panel").screenshot({path:path.join(root,"panel.png")});
    const url=await page.evaluate(()=>"http://127.0.0.1:"+window.API_PORT);
    assert.strictEqual((await fetch(url+"/ai/settings")).status,403);
    const [entities,yt]=await page.evaluate(async url=>[
      await (await fetch(url+"/entities_props")).json(),
      await (await fetch(url+"/values_yt",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({table:"data",column:"roll_deg",isExtra:false})})).json()
    ],url);
    assert(entities.ok && entities.data[0].props.length===601);
    assert(yt.ok && yt.values[240].roll_deg===31);
    console.log("2D / 3D data OK");
    for(const [label,ext] of [["Markdown","md"],["导出 PDF","pdf"]]){
      const target=path.join(root,"sample."+ext);
      const start=Date.now()-100;
      await button(label).click();
      for(let i=0;i<100 && (!fs.existsSync(target)||fs.statSync(target).mtimeMs<start);i++)await page.waitForTimeout(100);
      assert(fs.statSync(target).mtimeMs>=start && fs.statSync(target).size>500,ext);
    }
    assert(fs.readFileSync(path.join(root,"sample.md"),"utf8").includes("复核建议"));
    const md=fs.readFileSync(path.join(root,"sample.md"),"utf8");
    assert(md.includes("模拟接口复盘") && !md.includes(mock.key));
    console.log("exports OK");
    mock.fail=true;
    await button("重新分析").click();
    await page.getByText(/HTTP 429/).waitFor();
    assert(!(await page.locator(".flight-report").innerText()).includes(mock.key));
    mock.fail=false;
    console.log("429 fallback OK");
    await button("重新分析").click();
    await page.getByText(/模拟接口复盘/).waitFor();
    await button("收起分析").click();
    await page.locator(".navbar-nav").last().locator(".nav-link").first().click();
    await page.locator(".js-plotly-plot").first().waitFor();
    const view=page.locator(".navbar-nav").last().locator(".nav-link").last();
    await view.click();
    await page.locator(".Pane2 canvas").first().waitFor();
    await view.click();
    console.log("3D canvas OK");
    await page.getByText("Loader",{exact:true}).click();
    await upload("minimal-synthetic.csv");
    await page.locator(".flight-report").getByText(/数据不足/).waitFor();
    assert(!(await page.locator(".flight-report").innerText()).includes("19.6"));
    await button("AI 设置").click();
    await button("测试连接").click();
    await page.getByText(/API 连接成功/).waitFor();
    await button("保存设置").click();
    await page.getByText(/设置已保存/).waitFor();
    await button("收起分析").click();
    await page.getByText("Loader",{exact:true}).click();
    await page.getByText("demo-synthetic.csv",{exact:true}).click();
    await page.locator(".flight-report").getByText(/优先核对 24.00/).waitFor();
    console.log("history OK");
    assert.deepEqual(errors,[]);
    console.log("PASS · manual / plot / switch / settings");
  } finally {
    if(page && !page.isClosed()) {
      console.log((await page.locator("body").innerText()).slice(0,240));
      await page.screenshot({path:path.join(root,"smoke.png")}).catch(()=>{});
    }
    await app.close();
  }
  const reopened=await _electron.launch({executablePath:path.join(release,"TiPlot AI API.exe"),
    env:{...process.env,TIPLOT_HOME:home,SSL_CERT_FILE:path.join(root,"dev.pem")},timeout:25000});
  try {
    const p=await reopened.firstWindow();
    await p.waitForFunction(()=>document.querySelector(".loader-page table")?.innerText.includes("logs"));
    await p.getByText("demo-synthetic.csv",{exact:true}).click();
    await p.getByText(/模拟接口复盘/).waitFor({timeout:20000});
    console.log("PASS · restart with saved key");
  } finally { await reopened.close(); }
})().catch(e=>{console.error(e);process.exitCode=1});

