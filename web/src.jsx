import React,{useEffect,useState,useRef} from 'react'
import {createRoot} from 'react-dom/client'
import {X,Menu,Search,SlidersHorizontal,Download,Sparkles} from 'lucide-react'
import {api,modes,hints} from './api'
import {Icon,Select,Sidebar,Preview,Results,Manager,AddFolder} from './parts'
import './style.css'
import {LibraryPanel} from './library'
import './library.css'

const filters={ext:'',folder:'',days:'',minKB:'',filename:'',tag:'',excludeMatches:false}
function App(){
  const [info,setInfo]=useState({}),[draft,setDraft]=useState(''),[mode,setMode]=useState('full')
  const [opts,setOpts]=useState(null),[data,setData]=useState({items:[],count:0})
  const [selected,setSelected]=useState(null),[busy,setBusy]=useState(false)
  const [filter,setFilter]=useState(false),[advanced,setAdvanced]=useState(filters)
  const [menu,setMenu]=useState(false),[manage,setManage]=useState(false),[preview,setPreview]=useState(false)
  const [toast,setToast]=useState(''),[waiting,setWaiting]=useState(false)
  const [revision,refresh]=useState(0)
  const [library,setLibrary]=useState(false),[dark,setDark]=useState(false)
  const [exited,setExited]=useState(false)
  const record=useRef(false)
  const timer=useRef(),previous=useRef(false),last=useRef(''),request=useRef(),field=useRef()
  function notify(text){clearTimeout(timer.current);setToast(text);timer.current=setTimeout(()=>setToast(''),5000)}
  async function status(){
    try{
      const s=await api('status')
      setInfo(s)
      setOpts(o=>o||{scope:Object.keys(s.focus).length?'focus':'all',sort:'score',q:'',mode:'full',...filters})
      if(previous.current&&!s.busy||last.current&&last.current!==s.progress.last){
        refresh(x=>x+1)
        if(s.notice)notify(s.notice)
      }
      last.current=s.progress.last;previous.current=s.busy
    }catch(e){notify(e.message)}
  }
  useEffect(()=>{
    if(exited)return
    status()
    const loop=setInterval(status,3500)
    const hot=e=>{
      if(e.key==='Escape'){setManage(false);setMenu(false);setFilter(false);setPreview(false);setLibrary(false)}
      if((e.ctrlKey||e.metaKey)&&e.key==='k'){e.preventDefault();field.current.focus();field.current.select()}
    }
    window.addEventListener('keydown',hot)
    return ()=>{clearInterval(loop);window.removeEventListener('keydown',hot)}
  },[exited])
  async function load(offset=0){
    request.current?.abort()
    const ac=new AbortController()
    request.current=ac;setBusy(true)
    try{
      const remember=record.current
      record.current=false
      const r=await api('search',{...opts,offset,record:remember},ac.signal)
      if(ac.signal.aborted)return
      setData(old=>({...r,offset,items:offset?[...old.items,...r.items]:r.items}))
      if(!offset)setSelected(id=>r.items.some(d=>d.id===id)?id:r.items[0]?.id)
    }catch(e){if(!ac.signal.aborted)notify(e.message)}
    finally{if(!ac.signal.aborted)setBusy(false)}
  }
  useEffect(()=>{if(opts)load()},[opts,revision])
  const current=data.items.find(d=>d.id===selected)
  function apply(next){setOpts(o=>({...o,only:null,jump:null,state:'',...next}));setSelected(null);setPreview(false);setFilter(false)}
  function recall(s){
    const a=Object.fromEntries(Object.keys(filters).map(k=>[k,s[k]??filters[k]]))
    setDraft(s.q||'');setMode(s.mode||'full');setAdvanced(a)
    apply({...a,q:'',scope:'all',mode:'full',...s});setLibrary(false)
    if(s.only)setPreview(true)
  }
  function choose(scope,root=''){
    setMenu(false)
    if(['issues','locked'].includes(scope)){
      setDraft('');setAdvanced(filters);apply({scope,root,q:'',...filters})
    }else apply({scope,root})
  }
  async function run(op,params={}){
    try{
      if(op==='settings')setInfo(s=>({...s,record:params.history??s.record,archives:params.archives??s.archives}))
      await api(op,params)
      if(op==='star'){
        if(opts.scope==='star')refresh(x=>x+1)
        else setData(d=>({...d,items:d.items.map(i=>i.id===params.id?{...i,star:params.star}:i)}))
      }
      if(op==='tags'){
        setData(d=>({...d,items:d.items.map(i=>i.id===params.id?{...i,tags:params.tags}:i)}))
        await status();notify('标签已保存')
      }
      if(op==='settings'){await status();notify('设置已保存')}
      if(['unlock','scan','backup'].includes(op)){
        previous.current=true;notify(op==='backup'?'正在生成加密备份':op==='scan'?'正在更新索引':'正在本机验证并提取正文')
        await status()
      }
    }catch(e){if(op==='settings')await status();notify(e.message)}
  }
  async function download(){
    try{
      const url=URL.createObjectURL(await api('csv',opts)),a=document.createElement('a')
      a.href=url;a.download='页寻-搜索结果.csv';a.click()
      setTimeout(()=>URL.revokeObjectURL(url),2000)
    }catch(e){notify(e.message)}
  }
  async function rewrite(){
    setWaiting(true)
    try{
      const result=await api('rewrite',{q:draft})
      const q=result.text.trim().slice(0,180)
      setMode('boolean');setDraft(q);apply({mode:'boolean',q,...advanced})
    }catch(e){notify(e.message)}finally{setWaiting(false)}
  }
  async function added(){
    previous.current=true
    await status();setManage(false);recall({scope:'all'});refresh(x=>x+1)
    notify('文件夹已添加，正在建立本机索引')
  }
  async function quit(){
    try{await api('quit');setExited(true);window.close()}catch(e){notify(e.message)}
  }
  if(exited)return <div className="empty">页寻已退出，可以关闭此窗口。</div>
  if(!opts)return <div className="empty">{toast||'正在读取本地索引…'}</div>
  if(info.encrypted&&info.roots?.length===0)return <main className="first-library">
    <section><div className="welcome-logo"><Search/>页寻</div>
      <h1>从一个文件夹开始</h1>
      <p>选择存放课件、笔记或文档的文件夹。页寻会搜索其中的文件和子文件夹，原件保持不变。</p>
      <AddFolder info={info} done={added}/>
      <small>索引保存在本机，由当前 Windows 账户解锁。以后可以在「索引管理」添加更多位置。</small>
      <button className="quit" onClick={quit}>退出页寻</button>
    </section>
  </main>
  const active=Object.keys(filters).some(k=>opts[k])
  return <div className={'shell '+(dark?'night':'')}>
    {menu&&<div className="mask" onClick={()=>setMenu(false)}/>}
    <Sidebar info={info} opts={opts} choose={choose} manage={()=>{setManage(true);setMenu(false)}} open={menu}
      library={()=>{setLibrary(true);setMenu(false)}} dark={dark} theme={()=>setDark(!dark)}/>
    <main>
      <form className="searchbar" onSubmit={e=>{e.preventDefault();record.current=true;apply({q:draft,mode,...advanced})}}>
        <Icon title="选择范围" cls="menu" onClick={()=>setMenu(true)}><Menu/></Icon>
        <div className="input"><Search/><input aria-label="搜索内容" ref={field} value={draft} autoFocus maxLength={180} placeholder={hints[mode]} onChange={e=>setDraft(e.target.value)}/>
          {draft&&<Icon title="清空" onClick={()=>{setDraft('');apply({q:''});field.current.focus()}}><X/></Icon>}
        </div>
        <Select value={mode} options={modes} label="搜索模式" onChange={m=>{setMode(m);field.current.focus()}}/>
        <button className="primary" type="submit">搜索</button>
        <em/><button type="button" className={'outline '+(active||filter?'active':'')} onClick={()=>setFilter(!filter)} aria-label="筛选" aria-expanded={filter}><SlidersHorizontal/><span>筛选</span></button>
      </form>
      {filter&&<div className="filters">
        <label>文件格式<input value={advanced.ext} placeholder="pdf, docx" onChange={e=>setAdvanced({...advanced,ext:e.target.value})}/></label>
        <label>文件名包含<input value={advanced.filename} placeholder="关键词" onChange={e=>setAdvanced({...advanced,filename:e.target.value})}/></label>
        <Select label="标签筛选" value={advanced.tag} options={{'':'全部标签',...Object.fromEntries((info.tags||[]).map(t=>[t,t]))}} onChange={tag=>setAdvanced({...advanced,tag})}/>
        <label>路径包含<input value={advanced.folder} placeholder="文件夹名" onChange={e=>setAdvanced({...advanced,folder:e.target.value})}/></label>
        <label>最小 KB<input type="number" min="0" value={advanced.minKB} onChange={e=>setAdvanced({...advanced,minKB:e.target.value})}/></label>
        <Select label="修改时间" value={advanced.days} options={{'':'不限时间','7':'最近 7 天','30':'最近 30 天','365':'最近一年'}} onChange={days=>setAdvanced({...advanced,days})}/>
        {!['semantic','hybrid'].includes(mode)&&<label className="toggle"><input type="checkbox" checked={advanced.excludeMatches} onChange={e=>setAdvanced({...advanced,excludeMatches:e.target.checked})}/>反向搜索</label>}
        <button onClick={()=>{setAdvanced(filters);apply(filters)}}>重置</button>
        <button className="primary" onClick={()=>{record.current=true;apply({q:draft,mode,...advanced})}}>应用</button>
        {info.ai&&<button title="将问题交给本机 Ollama 提炼为关键词" disabled={!draft||waiting} onClick={rewrite}><Sparkles/>{waiting?'处理中':'智能检索'}</button>}
      </div>}
      <div className="workspace">
        <section className="results">
          <header className="summary">
            <h2 title={(data.pages||0)+' 页命中 · '+(data.ms||0)+' ms'}>{data.count} 个结果</h2>
            <Select label="排序" value={opts.sort} options={{score:'相关性优先',recent:'最近修改',name:'文件名称',large:'文件大小'}} onChange={sort=>apply({sort})}/>
            <button className="outline" title="导出结果" disabled={!data.count} onClick={download}><Download/><span>导出结果</span></button>
          </header>
          {opts.scope==='issues'&&!!info.stats?.locked&&<button className="locked" onClick={()=>choose('locked')}>{info.lockedPDF} 份 PDF、{info.stats.locked-info.lockedPDF} 份 Office 文件需要密码</button>}
          {opts.scope==='locked'&&<button className="locked" onClick={()=>choose('issues')}>只看需要密码的文档 · 返回待处理</button>}
          {!!opts.only&&<button className="locked" onClick={()=>choose('all')}>来自书签 · 返回全部文档</button>}
          {opts.q&&['semantic','hybrid'].includes(opts.mode)&&<div className="caption">{opts.mode==='semantic'?'按段落相似度返回前 100 份':'综合关键词与语义排名'} · {data.ms} ms</div>}
          <Results data={data} current={current} loading={busy} more={()=>load(data.items.length)} select={d=>{setSelected(d.id);setPreview(true)}} star={d=>run('star',{id:d.id,star:!d.star})}/>
        </section>
        <Preview key={current?.id} doc={current} opts={opts} back={()=>setPreview(false)} show={preview} notify={notify} run={run} busy={info.busy} ai={info.ai} encrypted={info.encrypted}/>
      </div>
    </main>
    {manage&&<Manager info={info} run={run} close={()=>setManage(false)} pick={choose} added={added} quit={quit}/>}
    {library&&<LibraryPanel info={info} run={run} recall={recall} close={()=>setLibrary(false)} notify={notify}/>}
    {toast&&<div role="status" className="toast">{toast}</div>}
  </div>
}
createRoot(document.getElementById('root')).render(<App/>)
