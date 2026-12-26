const API_BASE_URL=(import.meta.env.VITE_API_BASE_URL||'').replace(/\/+$/,'')

export function apiUrl(path){return API_BASE_URL+'/api'+path}

export async function api(path,options){
 if(import.meta.env.PROD&&!API_BASE_URL)throw Error('Backend URL is not configured. Set VITE_API_BASE_URL in your frontend deployment and redeploy.')
 const url=apiUrl(path)
 let response
 try{response=await fetch(url,options)}catch(error){
  const message=error instanceof Error?error.message:String(error)
  throw Error(`Could not connect to the API at ${url}. Check the backend URL and CORS settings. ${message}`)
 }
 if(!response.ok){
  let detail
  try{detail=(await response.json()).detail}catch{}
  throw Error(typeof detail==='string'?detail:`API request failed (${response.status} ${response.statusText}). Check the backend URL and server logs.`)
 }
 return response.status===204?null:response.json()
}
