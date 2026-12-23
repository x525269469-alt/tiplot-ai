const https = require("https");
const fs = require("fs");
const assert = require("assert");

module.exports = async function mock(root) {
  const state = {calls:[], key:"test-only-placeholder",fail:false};
  const server = https.createServer({
    key:fs.readFileSync(root+"/dev.key"),cert:fs.readFileSync(root+"/dev.pem")
  },(req,res)=>{
    let body="";
    req.setEncoding("utf8");
    req.on("data",d=>body+=d);
    req.on("end",()=>{
      const data=JSON.parse(body);
      assert.strictEqual(req.url,"/v1/chat/completions");
      assert.strictEqual(req.headers.authorization,"Bearer "+state.key);
      assert.strictEqual(data.model,"demo-api");
      assert(!body.includes(state.key));
      const prompt=data.messages[0].content;
      assert(!/demo-synthetic|roll_deg|10\.0001|latitude|longitude/.test(prompt));
      state.calls.push(prompt);
      if(state.fail){
        res.writeHead(429);
        res.end("private diagnostic "+state.key);
        return;
      }
      const content=prompt.includes("19.60")?
        "模拟接口复盘。24.00 秒记录到电压 19.60 V，建议结合电流曲线复核。":"OK";
      res.writeHead(200,{"Content-Type":"application/json"});
      res.end(JSON.stringify({choices:[{message:{content},finish_reason:"stop"}]}));
    });
  });
  await new Promise(resolve=>server.listen(0,"127.0.0.1",resolve));
  server.unref();
  state.base="https://127.0.0.1:"+server.address().port+"/v1";
  return state;
};
