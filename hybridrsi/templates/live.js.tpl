{
 live=true
 const token="__CSRF__"
 const originalCampaign=data.rows[0]?.campaign_id||data.control?.campaign
 const id=/^[\w.-]+$/.test(originalCampaign||'')?originalCampaign:'current'
 let url='/api/runs/'+id+'/'
 const bars=$('liveBar')
 bars.hidden=false
 let busy=false,waitFor=null
 async function request(key,payload){
  const opts={headers:{'X-RSI-Token':token}}
  if(payload!==undefined){opts.method='POST';opts.headers['Content-Type']='application/json';opts.body=JSON.stringify(payload)}
  const res=await fetch(url+key,opts)
  if(!res.ok)throw Error('操作未确认 · HTTP '+res.status+'，请刷新并核对回执')
  return res
 }
 function warn(message){$('alert').hidden=!message;$('alert').textContent=message||''}
 const words={running:'运行中',resuming:'恢复中',pausing:'暂停中',interrupting:'等待资源释放',paused:'已暂停',blocked:'待核对',stopped:'已停止',stopping:'停止中',reached:'已达标',budget_stop:'预算耗尽'}
 function controls(){
  const c=data.control
  bars.replaceChildren(el('b',c?'任务控制 · '+(words[c.stage]||c.stage):'只读观察'))
  if(c){
   const actions=[['pause','暂停',['running']],['interrupt','立即暂停',['running','pausing']],['resume','恢复',['paused']],['stop','停止',['running','paused','pausing','interrupting','resuming','blocked']]]
   for(let [action,title,allowed]of actions){
    let b=el('button',title)
    b.disabled=busy||!allowed.includes(c.stage)
    b.onclick=async()=>{
     if(busy)return
     if(action==='stop'&&!confirm('停止此任务后不能恢复，确认停止？'))return
     if(action==='interrupt'&&!confirm('将中断当前组，恢复后需整组重测，确认立即暂停？'))return
     busy=true;controls()
     try{
      let resp=await (await request('commands',{action,command_id:crypto.randomUUID(),revision:c.revision,generation:c.generation})).json()
      waitFor=resp.id;warn('已受理，正在核对状态')
     }catch(e){warn(e.message)}
     finally{busy=false;await refresh()}
    }
    bars.append(b)
   }
  }
  bars.append(el('small','上次刷新 '+new Date().toLocaleTimeString()+' · 每 2 秒检查增量'))
 }
 async function refresh(){
  if(busy)return
  busy=true
  try{
   let x=await (await request('events?after='+data.cursor)).json()
   if(id==='current'&&x.rows.length&&/^[a-zA-Z0-9_.-]+$/.test(x.rows[0].campaign_id))url='/api/runs/'+x.rows[0].campaign_id+'/'
   const changed=!!x.rows.length||data.control?.revision!==x.control?.revision
   if(changed){
    let all=data.rows.concat(x.rows)
    data.rows=all;data.cursor=x.cursor;data.cutoff=x.cursor;data.generated=x.generated;data.control=x.control
    for(let r of x.rows)data.counts[r.type]=(data.counts[r.type]||0)+1
    data.restricted+=x.restricted;data.sha256='请导出冻结报告核对'
    render()
   }
   if(waitFor){
    let rc=await(await request('commands?id='+encodeURIComponent(waitFor))).json()
    if(rc.status!=='pending'){waitFor=null;warn(rc.status==='done'?'操作已完成':'请核对命令结果 · '+rc.status)}
   }else warn(x.issue)
  }catch(err){warn('实时同步中断，已保留上次确认值。'+err.message)}
  finally{busy=false;controls()}
 }
 let exp=el('button','导出完整 HTML')
 exp.onclick=async()=>{
  exp.disabled=true
  try{
   let job=await(await request('exports',{})).json()
   let report=await(await request('exports?id='+job.id)).blob()
   let a=el('a');a.href=URL.createObjectURL(report);a.download=id+'-through-'+job.through+'-'+job.id.slice(0,8)+'.html';a.click()
   setTimeout(()=>URL.revokeObjectURL(a.href),30000)
  }catch(e){warn(e.message)}
  finally{exp.disabled=false}
 }
 $('toolbar').append(exp);$('mode').textContent='本机实时服务'
 render();controls();setInterval(refresh,2000)
}
