import React,{useState,useEffect,useRef} from 'react'
import {ChevronDown,ChevronLeft,ChevronRight,Minus,Plus,Star,LockKeyhole,
Folder,FolderOpen,ExternalLink,Copy,FileText,FileSpreadsheet,Presentation,
ArrowLeft,BookOpen,Files,Clock3,Settings,FileSearch,SearchX,LoaderCircle,
Sparkles,Languages,X,RotateCw,CheckCircle2} from 'lucide-react'
import {api,bytes,labels,getName,unit,images} from './api'
import {Bookmark,Tags,Moon,Sun,BookmarkCheck,ShieldCheck,WrapText,ListOrdered} from 'lucide-react'
import {TagPanel} from './library'

export function Icon({title,children,onClick,cls='',disabled=false}){
  return <button type="button" title={title} aria-label={title} onClick={onClick} disabled={disabled} className={'icon '+cls}>{children}</button>
}
export function Select({value,onChange,options,label}){
  return <label className="select"><select aria-label={label} value={value} onChange={e=>onChange(e.target.value)}>
    {Object.entries(options).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select><ChevronDown size={16}/></label>
}
export function Mark({text='',marks=[]}){
  let prev=0
  const parts=[]
  marks.forEach(([a,b],i)=>{
    parts.push(text.slice(prev,a),<mark key={i}>{text.slice(a,b)}</mark>)
    prev=b
  })
  return <>{parts}{text.slice(prev)}</>
}
export function Sidebar({info,opts,choose,manage,open,library,dark,theme}){
  const item=(key,Icon,label,root='')=><button key={root||key} title={root||label}
    className={'nav '+(opts.scope===key && (!root||opts.root===root)?'active':'')}
    onClick={()=>choose(key,root)}><Icon/><span>{label}</span></button>
  return <aside className={open?'visible':''}>
    <div className="brand"><BookOpen/>页寻</div>
    {item('all',Files,'全部文档')}
    {!!Object.keys(info.focus||{}).length && item('focus',FileSearch,'重点 PDF')}
    {item('star',Star,'我的收藏')}
    <button className="nav" onClick={library}><Bookmark/>书签与历史</button>
    {item('issues',Clock3,'待处理')}
    <hr/><h4>索引位置</h4>
    <nav>{info.roots?.map(r=>item('root',Folder,getName(r),r))}</nav>
    <div className="bottom"><hr/>
      <div className={'status '+(info.busy?'running':'')}><i/>{info.busy?'正在更新':info.encrypted?'索引已加密':'本地索引'}<Icon title="切换主题" onClick={theme}>{dark?<Sun/>:<Moon/>}</Icon></div>
      <button className="nav" onClick={manage}><Settings/>索引管理</button>
    </div>
  </aside>
}
function DocIcon({ext}){
  if(ext==='pdf')return <svg className="file" width="32" height="36" viewBox="0 0 32 36" fill="none" aria-label="PDF">
    <path d="M3 5Q3 1 7 1H21L29 9V31Q29 35 25 35H7Q3 35 3 31Z" fill="#ea382d"/>
    <path d="M21 1V6Q21 9 24 9H29" fill="#ff9e93"/>
    <path d="M12 23C7 26 8 29 10.5 27Q15 22 17 12C17.5 8 14 8 14.5 12Q15.5 19 22 22C26 24 26 20 22 20Q16 20 12 23Z" stroke="white" strokeWidth="1.45" strokeLinejoin="round"/>
  </svg>
  const Type=ext.startsWith('xls')?FileSpreadsheet:ext.startsWith('ppt')?Presentation:FileText
  return <Type className="file" color={ext.startsWith('xls')?'#16834d':ext.startsWith('ppt')?'#d56420':'#3479cd'}/>
}
export function Results({data,current,select,star,loading,more}){
  const list=useRef()
  useEffect(()=>{if(!data.offset) list.current?.scrollTo(0,0)},[data])
  return <div className="list" ref={list} aria-busy={loading}>
    {data.items.map(d=>{
      const parent=d.path.slice(d.root.length+1).split(/[\\/]/).slice(0,-1)
      const path=[getName(d.root),...parent].join(' / ')
      return <div className={'row '+(current?.id===d.id?'chosen':'')} key={d.id}>
        <button className="rowmain" onClick={()=>select(d)}>
          <DocIcon ext={d.ext}/>
          <div className="rowtext"><div className="line">
            <strong title={d.name}><Mark text={d.name} marks={d.titleMarks}/></strong>
            {d.state==='locked'?<LockKeyhole size={17}/>:!!d.total&&<span>{d.similarity!=null?'相似度 '+d.similarity.toFixed(2):d.ids.length>1?d.ids.length+' '+unit(d)+'命中':'第 '+d.num+' '+unit(d)}</span>}
          </div>
          <p>{d.cut?'…':''}{d.snippet?<Mark text={d.snippet} marks={d.marks}/>:labels[d.state]}</p>
          <div className="meta" title={d.path}><Folder size={18}/><span>{path}</span><em/>{bytes(d.size)}{d.tags?.length>0&&<span className="tagline">{d.tags.join(' · ')}</span>}</div>
          </div>
        </button>
        <Icon title={d.star?'取消收藏':'收藏'} onClick={()=>star(d)} cls="star"><Star fill={d.star?'#f6b73c':'none'} color={d.star?'#d38d0a':'currentColor'}/></Icon>
      </div>
    })}
    {!data.items.length&&!loading&&<div className="empty"><SearchX/>没有符合条件的文档</div>}
    {data.items.length<data.count&&<button className="load" onClick={more} disabled={loading}>加载更多</button>}
    {loading&&<div className="spinner"><LoaderCircle className="spin"/></div>}
  </div>
}
function Unlock({doc,run,busy,encrypted}){
  const [batch,setBatch]=useState(true)
  const ref=useRef()
  function submit(e){
    e.preventDefault()
    const value=ref.current.value
    ref.current.value=''
    run('unlock',{id:doc.id,batch,password:value})
  }
  return <form className="unlock" onSubmit={submit} autoComplete="off">
    <LockKeyhole size={34}/><h2>需要打开密码</h2>
    <p>密码仅在本次索引时使用。正文将保存在本机{encrypted?'加密索引':'未加密的旧索引'}中，原文件保持加密。</p>
    <input type="password" aria-label="打开密码" placeholder={'输入 '+doc.ext.toUpperCase()+' 打开密码'} ref={ref} required maxLength={512} autoComplete="new-password"/>
    {doc.ext==='pdf'&&<label><input type="checkbox" checked={batch} onChange={e=>setBatch(e.target.checked)}/>应用到同一文件夹内待解锁的 PDF</label>}
    <button className="primary" disabled={busy}>{busy?'正在更新索引':'解锁并建立索引'}</button>
  </form>
}
function Sheet({doc,num,opts,original,zoom,notify}){
  const [wrap,setWrap]=useState(true),[numbers,setNumbers]=useState(false)
  const [page,setPage]=useState(null),[pic,setPic]=useState(''),[err,setErr]=useState('')
  const box=useRef()
  useEffect(()=>{
    let url,disposed=false
    const ac=new AbortController(), input={...opts,id:doc.id,num,passage:doc.num===num?doc.passage:null}
    setPage(null);setPic('');setErr('')
    api('detail',input,ac.signal).then(p=>{if(!disposed)setPage(p)}).catch(e=>{if(!disposed)setErr(e.message)})
    if(original) api('image',{id:doc.id,num},ac.signal).then(blob=>{
      if(disposed)return
      url=URL.createObjectURL(blob);setPic(url)
    }).catch(()=>{if(!disposed)setErr('原文预览不可用，请切换到识别文本或更新索引')})
    return ()=>{disposed=true;ac.abort();if(url)URL.revokeObjectURL(url)}
  },[doc.id,num,opts,original])
  useEffect(()=>{
    const t=setTimeout(()=>{
      const hit=box.current?.querySelector('mark,.hit')
      if(hit)hit.scrollIntoView({block:'center',inline:'nearest'})
      else box.current?.scrollTo(0,0)
    },80)
    return ()=>clearTimeout(t)
  },[page,pic])
  return <div className="canvas" ref={box}>
    {err?<div className="empty">{err}</div>:!page||original&&!pic?<div className="empty"><LoaderCircle className="spin"/></div>:
    original?<div className="paper" style={{width:zoom+'%'}}><img alt={'第 '+num+' 页'} src={pic}/>
      {page.rects.map(([l,t,r,b],i)=><i key={i} className="hit" style={{left:l*100+'%',top:t*100+'%',width:(r-l)*100+'%',height:(b-t)*100+'%'}}/>)}
    </div>:<div className="paper reading" style={{fontSize:16*zoom/100}}>
      <div className="readtop">{page.via==='ocr'?'本地 OCR · 请核对原文':page.via==='todo'?'等待识别':page.via==='bundle'?'包内文档':'提取文本'}
        <Icon title="自动换行" cls={wrap?'on':''} onClick={()=>setWrap(!wrap)}><WrapText/></Icon>
        <Icon title="显示行号" cls={numbers?'on':''} onClick={()=>setNumbers(!numbers)}><ListOrdered/></Icon>
        <Icon title="复制本页文字" onClick={()=>navigator.clipboard.writeText(page.text).then(()=>notify('已复制本页文字')).catch(()=>notify('请在页面中选取文字复制'))}><Copy size={17}/></Icon>
      </div>
      <article style={{whiteSpace:wrap?'pre-wrap':'pre',overflowX:'auto'}}>{numbers?<Numbered page={page}/>:<Mark text={page.text||'这页没有可搜索的文字'} marks={page.marks}/>}</article>
    </div>}
  </div>
}
function Numbered({page}){
  let at=0
  return page.text.split('\n').map((line,i)=>{
    const start=at
    at+=line.length+1
    const marks=page.marks.filter(([a,b])=>a<at-1&&b>start).map(([a,b])=>[Math.max(0,a-start),Math.min(line.length,b-start)])
    return <div key={i} className="numbered"><small>{i+1}</small><span><Mark text={line} marks={marks}/></span></div>
  })
}
export function Preview({doc,opts,back,show,notify,run,busy,ai,encrypted}){
  const [num,setNum]=useState(doc?.num||1)
  const [zoom,setZoom]=useState(100),[raw,setRaw]=useState(!doc?.passage)
  const [tags,setTags]=useState(false),[marked,setMarked]=useState(false)
  const [answer,setAnswer]=useState(''),[thinking,setThinking]=useState(false)
  const available=doc&&images.includes(doc.ext)&&!doc.protected
  const original=available&&raw
  useEffect(()=>{setNum(opts.jump||doc?.num||1);setAnswer('');if(doc?.passage)setRaw(false)},[doc?.id,opts])
  useEffect(()=>{
    if(!doc?.total)return
    let live=true
    api('isMarked',{id:doc.id,num}).then(r=>{if(live)setMarked(r.marked)}).catch(()=>{})
    return ()=>{live=false}
  },[doc?.id,num])
  async function bookmark(){
    try{
      await api('bookmark',{id:doc.id,num,remove:marked,title:'第 '+num+' '+unit(doc)})
      setMarked(!marked);notify(marked?'已移除书签':'已保存到书签与历史')
    }catch(e){notify(e.message)}
  }
  function change(n){setNum(Math.max(1,Math.min(doc.total,n||1)));setAnswer('')}
  async function ask(op){
    setThinking(true);setAnswer('')
    try{setAnswer((await api(op,{id:doc.id,num})).text)}catch(e){notify(e.message)}
    finally{setThinking(false)}
  }
  if(!doc)return <section className="preview"><div className="empty"><BookOpen/>选择文档查看内容</div></section>
  return <section className={'preview '+(show?'visible':'')}>
    <header className="dochead"><Icon title="返回结果" cls="back" onClick={back}><ArrowLeft/></Icon>
      <div className="title"><strong title={doc.name}>{doc.name}</strong>
        <small title={doc.path}><Folder size={17}/><span>{[getName(doc.root),...doc.path.slice(doc.root.length+1).split(/[\\/]/).slice(0,-1)].join(' / ')}</span></small></div>
      <Icon title="编辑标签" onClick={()=>setTags(true)}><Tags/></Icon>
      {!!doc.total&&<Icon title={marked?'移除本页书签':'添加本页书签'} cls={marked?'on':''} onClick={bookmark}>{marked?<BookmarkCheck/>:<Bookmark/>}</Icon>}
      <button title="在文件夹中打开" onClick={()=>run('folder',{id:doc.id})}><FolderOpen/><span>在文件夹中打开</span></button>
      <button title="打开文件" onClick={()=>run('open',{id:doc.id})}><ExternalLink/><span>打开文件</span></button>
    </header>
    {tags&&<TagPanel doc={doc} run={run} close={()=>setTags(false)}/>}
    {doc.state==='locked'?<Unlock doc={doc} run={run} busy={busy} encrypted={encrypted}/>:!doc.total?
      <div className="empty"><FileText/>{labels[doc.state]}{doc.note?' · '+doc.note:''}</div>:
    <>
    <div className="tools">
      <div className="tabs">{available&&<button className={original?'blue':''} onClick={()=>setRaw(true)}>原文</button>}
        <button className={!original?'blue':''} onClick={()=>setRaw(false)}>识别文本</button>
      </div>
      <div className="pager">
        <Icon title="上一页" disabled={num<=1} onClick={()=>change(num-1)}><ChevronLeft/></Icon>
        <span><input aria-label="跳转页码" key={num} type="number" defaultValue={num} min="1" max={doc.total} onBlur={e=>{change(+e.target.value);e.target.value=Math.max(1,Math.min(doc.total,+e.target.value||1))}}
          onKeyDown={e=>{if(e.key==='Enter')e.currentTarget.blur()}}/> / {doc.total}</span>
        <Icon title="下一页" disabled={num>=doc.total} onClick={()=>change(num+1)}><ChevronRight/></Icon>
      </div>
      <div className="zoom"><Icon title="缩小" disabled={zoom<=50} onClick={()=>setZoom(zoom-25)}><Minus/></Icon>
        <button title="还原缩放" onClick={()=>setZoom(100)}>{zoom}%</button>
        <Icon title="放大" disabled={zoom>=250} onClick={()=>setZoom(zoom+25)}><Plus/></Icon></div>
    </div>
    {(doc.ids.length>1||!original&&ai)&&<div className="jumps">
      {doc.ids.length>1&&<Select label="命中位置" value={doc.ids.includes(num)?num:''} onChange={n=>change(+n)}
        options={{'':doc.ids.length+' 处命中',...Object.fromEntries(doc.ids.map(n=>[n,'命中 · 第 '+n+' '+unit(doc)]))}}/>}
      {!original&&ai&&<><button disabled={thinking} onClick={()=>ask('summary')}><Sparkles/>本机摘要</button>
        <button disabled={thinking} onClick={()=>ask('translate')}><Languages/>翻译</button></>}
    </div>}
    {(answer||thinking)&&<div className="answer"><Icon title="关闭" onClick={()=>setAnswer('')}><X/></Icon>
      {thinking?'本地模型正在处理本页…':answer}</div>}
    <Sheet doc={doc} num={num} opts={opts} original={original} zoom={zoom} notify={notify}/>
    </>}
  </section>
}
export function AddFolder({info,done}){
  const [path,setPath]=useState(''),[pending,setPending]=useState(false),[error,setError]=useState('')
  async function choose(){
    setPending(true);setError('')
    try{
      const answer=await api('pick')
      if(answer.path)setPath(answer.path)
    }catch{setError('无法打开选择器，请填写完整路径。')}
    finally{setPending(false)}
  }
  async function submit(e){
    e.preventDefault()
    if(!path.trim()||pending||info.busy)return
    setPending(true);setError('')
    try{
      await api('settings',{addRoot:path.trim()})
      setPath('');await done()
    }catch(err){setError(err.message)}
    finally{setPending(false)}
  }
  return <form className="folder-entry" onSubmit={submit}>
    <div><input value={path} onChange={e=>setPath(e.target.value)} aria-label="文件夹路径" placeholder="粘贴本机文件夹路径" disabled={pending}/>
    {info.picker&&<button type="button" onClick={choose} disabled={pending}><FolderOpen/>浏览</button>}</div>
    {error&&<p role="alert">{error}</p>}
    <button type="submit" className="primary" disabled={!path.trim()||pending||info.busy}>{pending?'请稍候…':'添加并开始索引'}</button>
  </form>
}

export function Manager({info,run,close,pick,added,quit}){
  const stats=info.stats||{},focus=info.focus||{}
  const sum=o=>Object.values(o).reduce((a,b)=>a+b,0)
  return <div className="shade" onClick={close}><div className="dialog" role="dialog" aria-label="索引管理" onClick={e=>e.stopPropagation()}>
    <Icon title="关闭" onClick={close}><X/></Icon><h2>索引管理</h2>
    <p>共 {sum(stats)} 份文档 · {stats.ready||0} 份已有正文</p>
    {sum(focus)>0&&<p>重点 PDF 共 {sum(focus)} 份 · {focus.ready||0} 份已有正文</p>}
    <div className="counts">{Object.entries(stats).filter(([s])=>s!=='ready').map(([s,n])=>
      <button key={s} onClick={()=>{pick(s==='locked'?'locked':'issues');close()}}>{labels[s]}<b>{n}</b></button>)}</div>
    <h4>索引位置</h4>{info.roots?.map(r=><p className="path" key={r}><Folder/>{r}</p>)}
    {info.encrypted&&<AddFolder info={info} done={added}/>}
    <p className="help">{info.ocr?'已启用本机 OCR':'未配置 OCR'}{info.interval?' · 打开时每 '+info.interval+' 秒检查变更':''}</p>
    <div className="securebox">
      <h3><ShieldCheck/>{info.encrypted?'SQLCipher · 当前 Windows 账户解锁':'当前使用未加密的旧库'}</h3>
      <p>语义索引 · {info.semantic?.indexed?.toLocaleString()} / {info.semantic?.total?.toLocaleString()} 个非空页段</p>
      <progress value={info.semantic?.indexed||0} max={info.semantic?.total||1}/>
      <small>{info.semantic?.count?.toLocaleString()} 个向量片段 · {info.semantic?.state==='ready'?'已就绪':info.semantic?.state==='building'?'生成中':'需要更新'}</small>
      <label className="toggle"><input type="checkbox" disabled={info.busy||!info.encrypted} checked={!!info.archives} onChange={e=>run('settings',{archives:e.target.checked})}/>仅索引不超过 128 MB 的小型文档包</label>
      <div className="actions"><button disabled={info.busy||!info.encrypted} onClick={()=>run('backup')}>创建加密备份</button>
      <button disabled={info.busy||!info.semantic?.available} onClick={()=>run('settings',{semantic:true})}>补全语义索引</button></div>
    </div>
    {info.notice&&<p className="help">{info.notice}</p>}
    <div className="actions"><button disabled={info.busy} onClick={quit}>退出页寻</button><button disabled={info.busy} onClick={()=>run('scan',{retry:true})}>重试未提取文件</button>
    <button disabled={info.busy} className="primary" onClick={()=>run('scan')}><RotateCw/>{info.busy?'正在更新':'立即更新'}</button></div>
  </div></div>
}
