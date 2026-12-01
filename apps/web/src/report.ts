// Keep composition identical to civicfix.report_text; never send notes to a model.
export function composeReport(description: string, observations = '', location?: {label: string; confirmed?: boolean} | null): string {
  const body = [description.trim(), observations.trim() ? `The reporter states: "${observations.trim()}"` : '']
    .filter(Boolean).join('\n\n')
  const label = location?.confirmed === true ? location.label.trim() : ''
  return label && body ? `At ${label}: ${body}` : body
}
