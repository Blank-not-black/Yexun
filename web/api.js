const key=location.hash.slice(1) || sessionStorage.getItem('session')
if(key)sessionStorage.setItem('session',key)
history.replaceState(null,'','/')
export async function api(op,data={},signal){
  const r=await fetch('/'+op,{method:'POST',signal,headers:{'X-Key':key||'', 'Content-Type':'application/json'},body:JSON.stringify(data)})
  if(r.status===403)throw Error('会话已失效，请重新启动页寻')
  if(!r.ok)throw Error((await r.json()).error || '请求未成功')
  return op==='image'||op==='csv'?r.blob():r.json()
}
export const getName=path=>path?.split(/[\\/]/).pop()?.replace(/^Downloads$/,'下载')
export const unit=d=>d?.ext==='pdf'?'页':'段'
export const bytes=n=>n>=1048576?(n/1048576).toFixed(1)+' MB':Math.ceil(n/1024)+' KB'
export const labels={new:'等待索引',empty:'未识别出正文',locked:'需要打开密码',offline:'原文件读取超时',error:'解析失败',partial:'部分页面识别失败',ocr:'正在识别扫描页',ready:'已索引'}
export const modes={full:'全文搜索',hybrid:'混合搜索',semantic:'语义搜索',body:'仅搜正文',name:'仅搜文件名',boolean:'布尔搜索',regex:'正则搜索',fuzzy:'模糊搜索',han:'繁简搜索'}
export const hints={boolean:'空格表示同时包含，| 表示或，- 排除，例如 网络 协议 -实验 | TCP',regex:'在原始文本内查找，例如 TCP|UDP',fuzzy:'容许少量错字，建议输入四个字以上',name:'搜索文件名',full:'搜索文件名或正文',body:'搜索文档正文'}
export const images=['pdf','png','bmp','jpg','jpeg','webp','tif','tiff']
Object.assign(hints,{semantic:'用一句话描述你想找的内容',hybrid:'同时查找关键词和相关段落',han:'输入简体或繁体关键词'})
