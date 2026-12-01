import {afterEach,expect,it,vi} from 'vitest'
import {cleanup,fireEvent,render,screen,waitFor} from '@testing-library/react'
import App from './App'
vi.mock('./MapPicker',()=>({default:()=> <div>Map coordinate alternative</div>}))
afterEach(()=>{cleanup();localStorage.clear();vi.unstubAllGlobals()})
it('recovers an expired draft and explains privacy and the manual reporting boundary',async()=>{
 localStorage.setItem('civicfix-draft','expired')
 vi.stubGlobal('fetch',vi.fn(async(input:RequestInfo|URL)=>{const url=String(input);if(url.endsWith('/session'))return new Response(JSON.stringify({csrf_token:'test'}));if(url.endsWith('/capabilities'))return new Response(JSON.stringify({simulated:true}));if(url.endsWith('/drafts/expired'))return new Response(JSON.stringify({error:{code:'not_found',message:'Unavailable'}}),{status:404});return new Response(JSON.stringify({draft:{id:'new',revision:1,state:'draft',expires_at:'2099-01-01T12:00:00Z',description:'',user_observations:'',eligibility:{can_analyze:false,can_review:false,can_prepare:false}}}))}))
 render(<App/>);await screen.findByRole('heading',{name:'Start with a photo'});expect(screen.getByText(/Simulated test mode/)).toBeInTheDocument();expect(screen.getByText(/you submit it yourself/)).toBeInTheDocument();expect(screen.getByLabelText('Upload issue photo')).toBeInTheDocument();await waitFor(()=>expect(localStorage.getItem('civicfix-draft')).toBe('new'))
})
it('shows typed AI failure and preserves an explicit manual correction path',async()=>{
 localStorage.setItem('civicfix-draft','failed')
 const draft={id:'failed',revision:5,state:'needs_correction',expires_at:'2099-01-01T12:00:00Z',description:'',user_observations:'',category:'pothole',photo:{id:'p'},analysis:{job_id:'j',status:'failed',classifier:{status:'ok',result:{predicted_category:'pothole'}},description:{status:'error',error:{code:'invalid_output',message:'Model response failed validation.'}},reason_codes:['description_failed']},eligibility:{can_analyze:true,can_review:false,can_prepare:false}}
 vi.stubGlobal('fetch',vi.fn(async(input:RequestInfo|URL)=>{const url=String(input);return new Response(JSON.stringify(url.endsWith('/session')?{csrf_token:'test'}:url.endsWith('/capabilities')?{simulated:false}:url.endsWith('/feedback')?{job_id:'j',classification:'open',description:'unavailable',experience:'open'}:{draft}))}))
 render(<App/>);await screen.findByRole('heading',{name:'A useful starting point'});expect(screen.getByText('Model response failed validation.')).toBeInTheDocument();expect(screen.getByText(/Needs correction: Description failed/)).toBeInTheDocument();expect(screen.getByRole('button',{name:'Confirm my category and description'})).toBeDisabled();expect(screen.getByLabelText('Reason for manual confirmation')).toBeInTheDocument()
 fireEvent.click(screen.getByText('Rate AI suggestions'))
 expect(await screen.findByRole('button',{name:/^Correct$/})).toBeInTheDocument()
 expect(screen.queryByText('How was the suggested description?')).toBeNull()
})

it('updates the combined preview immediately and preserves the original AI suggestion',async()=>{
 localStorage.setItem('civicfix-draft','rich')
 const original='A hole is visible in the pavement. Its edges are irregular. A square metal cover is beside it.'
 const draft={id:'rich',revision:5,state:'needs_correction',expires_at:'2099-01-01T12:00:00Z',description:original,user_observations:'',category:'pothole',location:{label:'SE 7th Avenue',confirmed:true},photo:{id:'p'},field_sources:{category:'clip',description:'qwen'},analysis:{job_id:'j',status:'succeeded',classifier:{status:'ok',result:{predicted_category:'pothole'}},description:{status:'ok',result:{suggested_description:original,visible_observations:[]}},reason_codes:[]},eligibility:{can_analyze:true,can_review:false,can_prepare:false}}
 const fetcher=vi.fn(async(input:RequestInfo|URL)=>{const url=String(input);return new Response(JSON.stringify(url.endsWith('/session')?{csrf_token:'test'}:url.endsWith('/capabilities')?{simulated:false}:url.endsWith('/feedback')?{job_id:'j',classification:'open',description:'open',experience:'open'}:{draft}))})
 vi.stubGlobal('fetch',fetcher)
 render(<App/>);await screen.findByRole('heading',{name:'A useful starting point'})
 const preview=screen.getByLabelText('Combined report preview')
 expect(preview.textContent).toBe(`At SE 7th Avenue: ${original}`)
 fireEvent.change(screen.getByLabelText(/Issue description/),{target:{value:'My corrected description.'}})
 const calls=fetcher.mock.calls.length
 fireEvent.change(screen.getByLabelText(/Your observations/),{target:{value:'This is a hydrant. It has leaked for weeks.'}})
 expect(preview.textContent).toBe('At SE 7th Avenue: My corrected description.\n\nThe reporter states: "This is a hydrant. It has leaked for weeks."')
 expect(screen.getByLabelText(/Issue category/)).toHaveValue('pothole')
 expect(screen.getByLabelText(/Issue description/)).toHaveValue('My corrected description.')
 expect(screen.getByText(original,{exact:false,selector:'p'})).toBeInTheDocument()
 expect(fetcher).toHaveBeenCalledTimes(calls)
 fireEvent.change(screen.getByLabelText(/Your observations/),{target:{value:''}})
 expect(preview.textContent).toBe('At SE 7th Avenue: My corrected description.')
})

it('keeps edits made while analysis is running when new suggestions arrive',async()=>{
 localStorage.setItem('civicfix-draft','pending')
 const original='The new AI description. It has more detail. The surroundings are described.'
 const draft={id:'pending',revision:5,state:'analyzing',expires_at:'2099-01-01T12:00:00Z',description:'',user_observations:'',category:'pothole',photo:{id:'p'},analysis:{job_id:'j',status:'running',reason_codes:[]},eligibility:{can_analyze:false,can_review:false,can_prepare:false}}
 let reads=0
 vi.stubGlobal('fetch',vi.fn(async(input:RequestInfo|URL)=>{
  const url=String(input)
  if(url.endsWith('/session'))return new Response(JSON.stringify({csrf_token:'test'}))
  if(url.endsWith('/capabilities'))return new Response(JSON.stringify({simulated:false}))
  if(url.endsWith('/feedback'))return new Response(JSON.stringify({job_id:'j',classification:'open',description:'open',experience:'open'}))
  reads++
  return new Response(JSON.stringify({draft:reads===1?draft:{...draft,revision:6,state:'needs_correction',description:original,user_observations:'',analysis:{job_id:'j',status:'succeeded',description:{status:'ok',result:{suggested_description:original}},reason_codes:[]}}}))
 }))
 render(<App/>);await screen.findByRole('heading',{name:'A useful starting point'})
 fireEvent.change(screen.getByLabelText(/Issue description/),{target:{value:'My edit during analysis.'}})
 fireEvent.change(screen.getByLabelText(/Your observations/),{target:{value:'My observation.'}})
 await waitFor(()=>expect(screen.getByRole('button',{name:'Analyze again'})).toBeInTheDocument(),{timeout:3000})
 expect(screen.getByLabelText(/Issue description/)).toHaveValue('My edit during analysis.')
 expect(screen.getByLabelText(/Your observations/)).toHaveValue('My observation.')
 expect(screen.getByLabelText('Combined report preview').textContent).toBe('My edit during analysis.\n\nThe reporter states: "My observation."')
 expect(screen.getByText(original,{exact:false,selector:'p'})).toBeInTheDocument()
})
