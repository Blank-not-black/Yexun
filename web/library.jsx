import React,{useEffect,useState} from 'react'
import {X,Bookmark,History,Trash2} from 'lucide-react'
import {api,modes} from './api'

function Panel({title,children,close}){
  return <div className="shade" onClick={close}>
    <div className="dialog" role="dialog" aria-label={title} onClick={e=>e.stopPropagation()}>
      <button className="icon" title="关闭" onClick={close}><X/></button>
      <h2>{title}</h2>{children}
    </div>
  </div>
}

export function TagPanel({doc,run,close}){
  const [text,set]=useState(doc.tags.join('，'))
  async function save(e){
    e.preventDefault()
    const tags=[...new Set(text.split(/[,，]/).map(t=>t.trim()).filter(Boolean))]
    await run('tags',{id:doc.id,tags});close()
  }
  return <Panel title="编辑标签" close={close}><p className="help">{doc.name}</p>
    <form onSubmit={save}>
      <input className="taginput" aria-label="文档标签" autoFocus value={text} onChange={e=>set(e.target.value)} placeholder="多个标签用逗号分隔"/>
      <div className="actions"><button type="button" onClick={close}>取消</button><button className="primary">保存标签</button></div>
    </form>
  </Panel>
}

export function LibraryPanel({info,run,recall,close,notify}){
  const [list,set]=useState({bookmarks:[],history:[]})
  async function refresh(){
    try{set(await api('library'))}catch(e){notify(e.message)}
  }
  useEffect(()=>{refresh()},[])
  return <Panel title="书签与历史" close={close}>
    <h3><Bookmark/>本页书签</h3>
    {!list.bookmarks.length&&<p className="help">点击预览栏的书签图标，保存当前页。</p>}
    {list.bookmarks.map(b=><div className="saved" key={b.doc+'-'+b.num}>
      <button onClick={()=>recall({only:b.doc,jump:b.num})}><span>{b.name}</span><small>{b.title}</small></button>
      <button className="icon" title="移除书签" onClick={async()=>{await run('bookmark',{id:b.doc,num:b.num,remove:true});refresh()}}><X/></button>
    </div>)}
    <h3><History/>搜索历史</h3>
    <label className="toggle"><input type="checkbox" checked={!!info.record} disabled={info.busy||!info.encrypted}
        onChange={e=>run('settings',{history:e.target.checked})}/>在加密索引中保留最近 40 条搜索</label>
    {list.history.map((h,i)=><div className="saved" key={i}><button onClick={()=>recall(h)}><span>{h.q}</span><small>{modes[h.mode]}</small></button></div>)}
    {!!list.history.length&&<div className="actions"><button onClick={async()=>{await run('forget');refresh()}}><Trash2/>清空搜索历史</button></div>}
  </Panel>
}
