import { useState } from 'react'
import { api } from '../api'

const initialState = {
  transporterCode: '',
  transporterName: '',
  incumbent: false,
  shortlisted: true,
  emdAvailable: false,
  emdWaiverAvailable: false,
  pocs: [
    { name: '', phone: '', whatsapp: '', priority: 1 },
    { name: '', phone: '', whatsapp: '', priority: 2 },
  ],
}

export default function TransporterForm({ onCreated }) {
  const [form, setForm] = useState(initialState)
  const [submitting, setSubmitting] = useState(false)

  const updatePoc = (index, field, value) => {
    const pocs = [...form.pocs]
    pocs[index] = { ...pocs[index], [field]: value }
    setForm({ ...form, pocs })
  }

  const submit = async (e) => {
    e.preventDefault()
    setSubmitting(true)
    try {
      const payload = {
        ...form,
        pocs: form.pocs.filter((p) => p.name || p.phone || p.whatsapp),
      }
      await api.post('/admin/transporters', payload)
      setForm(initialState)
      onCreated?.()
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <form className="card" onSubmit={submit}>
      <h2>Add Transporter</h2>
      <div className="grid2">
        <input placeholder="Transporter code" value={form.transporterCode} onChange={(e) => setForm({ ...form, transporterCode: e.target.value })} />
        <input placeholder="Transporter name" required value={form.transporterName} onChange={(e) => setForm({ ...form, transporterName: e.target.value })} />
      </div>
      <div className="checks">
        <label><input type="checkbox" checked={form.incumbent} onChange={(e) => setForm({ ...form, incumbent: e.target.checked })} /> Incumbent</label>
        <label><input type="checkbox" checked={form.shortlisted} onChange={(e) => setForm({ ...form, shortlisted: e.target.checked })} /> Shortlisted</label>
        <label><input type="checkbox" checked={form.emdAvailable} onChange={(e) => setForm({ ...form, emdAvailable: e.target.checked })} /> EMD Available</label>
        <label><input type="checkbox" checked={form.emdWaiverAvailable} onChange={(e) => setForm({ ...form, emdWaiverAvailable: e.target.checked })} /> EMD Waiver Available</label>
      </div>
      {form.pocs.map((poc, idx) => (
        <div className="pocBlock" key={idx}>
          <h3>{idx === 0 ? 'Primary POC' : 'Secondary POC'}</h3>
          <div className="grid3">
            <input placeholder="Name" value={poc.name} onChange={(e) => updatePoc(idx, 'name', e.target.value)} />
            <input placeholder="Phone" value={poc.phone} onChange={(e) => updatePoc(idx, 'phone', e.target.value)} />
            <input placeholder="WhatsApp" value={poc.whatsapp} onChange={(e) => updatePoc(idx, 'whatsapp', e.target.value)} />
          </div>
        </div>
      ))}
      <button disabled={submitting}>{submitting ? 'Saving...' : 'Save Transporter'}</button>
    </form>
  )
}
