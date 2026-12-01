import {expect,it} from 'vitest'
import {composeReport} from './report'

it('keeps claims attributed verbatim and handles empty observations',()=>{
 const description='A hole is visible. The edges are irregular. A metal cover is nearby.'
 expect(composeReport(` ${description} `,' \n ')).toBe(description)
 const observations='This is a hydrant leak. I saw it yesterday. <script>untrusted</script>'
 expect(composeReport(description,observations)).toBe(`${description}\n\nThe reporter states: "${observations}"`)
 expect(composeReport('',observations)).toBe(`The reporter states: "${observations}"`)
})

it('adds the confirmed location to the description and keeps user landmarks attributed',()=>{
 const description='A depression contains loose asphalt.'
 const notes='It is next to the library entrance.'
 const location={label:' SE 7th Avenue ',confirmed:true}
 expect(composeReport(description,notes,location)).toBe(`At SE 7th Avenue: ${description}\n\nThe reporter states: "${notes}"`)
 expect(composeReport(description,'',location)).toBe(`At SE 7th Avenue: ${description}`)
 expect(composeReport(description,notes,{...location,confirmed:false})).toBe(composeReport(description,notes))
 expect(composeReport(description,notes,{label:'',confirmed:true})).toBe(composeReport(description,notes))
 expect(composeReport('','',location)).toBe('')
 expect(location.label).toBe(' SE 7th Avenue ')
})
