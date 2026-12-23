import React, {useEffect, useState} from "react";
import {createPortal} from "react-dom";
import {PORT} from "../../static/js/constants";
import "./assistant.css";

const columns = {time:"时间",altitude:"高度",speed:"速度",roll:"横滚",pitch:"俯仰",yaw:"航向",voltage:"电压",current:"电流",battery:"电量",satellites:"卫星数",hdop:"HDOP",lat:"纬度",lon:"经度"};
async function api(route, payload) {
  const res = await fetch("http://127.0.0.1:"+PORT+"/ai/"+route, payload ? {
    method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(payload)
  } : {cache:"no-store"});
  const value = await res.json();
  if (!res.ok) throw Error(value.error || "请求失败");
  return value;
}

export function AISettings() {
  const [cfg,set] = useState(null);
  const [msg,notify] = useState("");
  const [storedBase,remember] = useState("");
  const [busy,wait] = useState(false);
  useEffect(()=>{api("settings").then(v=>{set(v);remember(v.has_key?v.base_url:"");}).catch(()=>notify("请等待本机服务启动后重试。"));},[]);
  const change = part => {set({...cfg,...part});notify("");};
  async function action(test) {
    wait(true);
    try {
      const result=await api(test?"test":"settings",cfg);
      if(!test){set(result);remember(result.has_key?result.base_url:"");}
      notify(test?(cfg.mode==="cloud"?"API 连接成功。修改后请保存设置。":"本机分析服务可用。"):"设置已保存。可导入日志或重新分析。列名与单位更改后请重新打开日志。");
    } catch(e) {notify(e.message);}
    finally {wait(false);}
  }
  if(!cfg) return <p>{msg || "正在载入设置…"}</p>;
  return <section className="ai-settings">
    <h3>AI 分析设置</h3>
    {cfg.warning && <p className="ai-warning">{cfg.warning}</p>}
    <label>分析方式<select value={cfg.mode} disabled={busy} onChange={e=>{
      const mode=e.target.value;
      change({mode, port:mode==="compat"?1234:11434,api_key:"",
        ...(mode==="cloud"?cfg.provider:{model:""})});
    }}>
      <option value="builtin">仅本机统计与筛查</option>
      <option value="cloud">第三方 API · DeepSeek 等</option>
      <option value="ollama">本机 Ollama</option><option value="compat">本机兼容服务</option>
    </select></label>
    {cfg.mode==="builtin" && <p>不联网。需要生成式解读时，请在上方选择「第三方 API」。{cfg.has_key && !cfg.file_config?"保存此模式会清除已保存的 API 密钥。":""}</p>}
    {cfg.mode==="cloud" && <div className="ai-provider">
      <p>兼容 OpenAI Chat Completions。已预填 DeepSeek 示例，可按服务商文档修改。</p>
      <label>Base URL<input spellCheck={false} disabled={busy||cfg.file_config} value={cfg.base_url} onChange={e=>change({base_url:e.target.value.trim(),api_key:""})}/></label>
      <label>Model<input spellCheck={false} disabled={busy||cfg.file_config} value={cfg.model} onChange={e=>change({model:e.target.value.trim()})}/></label>
      {cfg.file_config ? <p>使用 api_config.json 中的配置。修改后请重启程序。</p> :
        <label>API Key<input type="password" autoComplete="off" spellCheck={false} disabled={busy} value={cfg.api_key||""}
          placeholder={cfg.has_key && storedBase===cfg.base_url?"已保存，留空沿用":"粘贴密钥，无需 Bearer"}
          onChange={e=>change({api_key:e.target.value.trim()})}/></label>}
      <p>请核对服务地址。修改地址后需重新输入密钥。界面填写的密钥由当前 Windows 账户加密保存。</p>
      <div className="ai-warning">启用后会向上方服务发送统计值、相对时间和少见点，可能产生费用。不会上传 CSV、经纬度或文件名。测试只发送简短消息。</div>
    </div>}
    {["ollama","compat"].includes(cfg.mode) && <>
      <label>127.0.0.1 端口<input type="number" value={cfg.port} onChange={e=>change({port:Number(e.target.value)})}/></label>
      <label>本机模型名称<input value={cfg.model} onChange={e=>change({model:e.target.value})} placeholder="请输入本地已安装的模型名"/></label>
      <p>仅连接你确认完全离线的推理服务。请先关闭服务自身的云端转发和遥测。</p>
    </>}
    <label>导入后自动分析<input type="checkbox" checked={cfg.auto} onChange={e=>change({auto:e.target.checked})}/></label>
    <label>数值时间单位<select value={cfg.time} onChange={e=>change({time:e.target.value})}>
      <option value="auto">自动 · 无标识相对时间按秒</option>
      {["s","ms","us","ns"].map(v=><option key={v}>{v}</option>)}
    </select></label>
    <label>无单位姿态角<select value={cfg.angle} onChange={e=>change({angle:e.target.value})}>
      <option value="rad">弧度 rad（原格式）</option><option value="deg">角度 °</option>
    </select></label>
    <details><summary>自定义 CSV 表头</summary>
      <p>填入完整列名。留空自动识别。无单位时采用 m、m/s、V、A、%。</p>
      {Object.entries(columns).map(([key,label])=><label key={key}>{label}<input value={cfg.fields[key]||""} placeholder="自动识别" onChange={e=>change({fields:{...cfg.fields,[key]:e.target.value}})}/></label>)}
    </details>
    <div className="ai-actions"><button disabled={busy} onClick={()=>action(false)}>保存设置</button>
    <button disabled={busy} onClick={()=>action(true)}>测试连接</button></div>
    <div role="status">{busy?"处理中…":msg}</div>
  </section>;
}

const caution="仅供复盘。记录时长不等同于留空时间，极值与少见组合不代表故障。请对照原始曲线核实。";
function sections(job) {
  const r=job.report;
  return [["少见数据组合", [...r.unusual,r.method]],["极值时刻",r.events],
    ["复核建议",r.tips],[(job.mode==="cloud"?"第三方 AI 解读 · ":"本机模型解读 · ")+job.model,job.answer?[job.answer]:[]],
    ["数据质量",[...r.notes,...(job.error?[job.error]:[])]]].filter(([,items])=>items.length);
}
function markdown(job) {
  const r=job.report;
  const escape=value=>String(value).replace(/[\\|*<>_[\]`#]/g, c=>"\\"+c).replace(/[\r\n]+/g," ");
  const lines=["# 四旋翼飞行分析报告","",escape(job.name)+" · "+r.rows+" 行 · "+escape(r.basis),"",r.summary,"",
    "|指标|来源|有效行|最小|平均|最大|","|---|---|---:|---:|---:|---:|"];
  for(const m of r.metrics) lines.push("|"+[m.name+" "+m.unit,m.source,m.count,m.low,m.mean??"—",m.high].map(escape).join("|")+"|");
  for (const [title,items] of sections(job)) lines.push("","## "+escape(title),"",...items.map(item=>"- "+escape(item)));
  return [...lines,"",caution,""].join("\n");
}

function Report({job}) {
  const r=job.report;
  return <article className="flight-report">
    <div className="ai-kicker">TIPLOT &nbsp; / &nbsp; {job.mode==="cloud"?"API 分析":"本机分析"} &nbsp; · &nbsp; 四旋翼</div>
    <h2>飞行分析报告</h2>
    <div className="ai-file">{job.name} · {r.rows} 行 · {r.basis}</div>
    <div className="ai-lead">{r.summary}</div>
    {r.metrics.length>0 && <table><thead><tr><th>指标 / 有效行</th><th>最小</th><th>平均</th><th>最大</th></tr></thead>
      <tbody>{r.metrics.map(m=><tr key={m.name}><td>{m.name} {m.unit}<small>{m.source} · {m.count}</small></td>
      <td>{m.low}</td><td>{m.mean??"—"}</td><td>{m.high}</td></tr>)}</tbody></table>}
    {sections(job).map(([title,items])=><section key={title} className={title.includes("解读")?"ai-interpretation":""}><h3>{title}</h3>
      {items.map((item,i)=><p key={i}>{item}</p>)}</section>)}
    <footer>{caution}</footer>
  </article>;
}

export default function Assistant({page}) {
  const [open,show]=useState(false);
  const [settings,toggle]=useState(false);
  const [job,set]=useState({});
  const [msg,notify]=useState("");
  const [saving,save]=useState(false);
  const running=["running","model"].includes(job.status);
  useEffect(()=>{
    let timer, active=true;
    async function refresh(){
      try {
        const data=await api("report");
        if(!active)return;
        set(data);
        if(["running","model"].includes(data.status)) timer=setTimeout(refresh,600);
      } catch { if(active)timer=setTimeout(refresh,1200); }
    }
    if(open || page==="home")refresh();
    return ()=>{active=false;clearTimeout(timer);};
  },[open,page,running]);
  useEffect(()=>{
    if(page==="home" && job.status && sessionStorage.getItem("ai-open")){
      if(job.status!=="empty") show(true);
      sessionStorage.removeItem("ai-open");
    }
  },[page,job.name,job.status]);
  async function exportFile(type) {
    save(true);
    try {
      const ok=await window.saveReport(type,markdown(job));
      notify(ok?"报告已保存。":"");
    } catch {notify("导出失败，请检查保存位置。");}
    finally {save(false);}
  }
  const busy=["running","model"].includes(job.status);
  return <>
    <button type="button" className="ai-open" onClick={()=>{show(!open);toggle(false);}}>AI 分析{busy?" …":""}</button>
    {open && createPortal(<aside className="ai-panel">
      <div className="ai-bar">
        <button onClick={()=>toggle(false)} aria-pressed={!settings}>飞行报告</button>
        <button onClick={()=>toggle(true)} aria-pressed={settings}>AI 设置</button>
        <button aria-label="收起分析" onClick={()=>show(false)}>×</button>
      </div>
      <div className="ai-scroll">
        {settings?<AISettings/>:<>
          {job.warning && <p className="ai-warning">{job.warning}</p>}
          {job.status==="empty" && <div className="ai-empty"><h3>等待主日志</h3>请先到「AI 设置」配置第三方 API，再导入 CSV。未配置时仅进行本机统计。其他格式保留原有可视化。</div>}
          {job.status==="idle" && <p>自动分析已关闭。点击下方按钮分析 {job.name}。</p>}
          {(!job.status || busy) && <p role="status">{job.status==="model"?(job.mode==="cloud"?"正在请求第三方 AI，您可以继续查看图表…":"正在等待本机模型解读…"):"正在读取本次数据…"}</p>}
          {job.error && !job.report && <p>{job.error}</p>}
          {job.report && <Report job={job}/>}
        </>}
      </div>
      {!settings && job.status && job.status!=="empty" && <div className="ai-bottom">
        <div role="status">{msg}</div>
        <div className="ai-actions">
          <button disabled={busy||saving} onClick={async()=>{notify("");try{set(await api("report",{}));}catch{notify("请重试。");}}}>{job.status==="idle"?"开始分析":"重新分析"}</button>
          <button disabled={!job.report||busy||saving} onClick={()=>exportFile("md")}>Markdown</button>
          <button disabled={!job.report||busy||saving} onClick={()=>exportFile("pdf")}>导出 PDF</button>
        </div>
      </div>}
    </aside>,document.body)}
  </>;
}
