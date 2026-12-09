import { useCallback, useEffect, useState } from 'react'
import {
  ArrowUpRight,
  BriefcaseBusiness,
  CalendarDays,
  Check,
  CheckCircle2,
  FileDown,
  LoaderCircle,
  ShieldCheck,
  Trash2,
  X,
} from 'lucide-react'
import { deleteApplication, downloadResumePdf, getApplications, updateApplicationStatus } from '../api'
import CopyButton from './CopyButton'

const STATUSES = ['Drafted', 'Applied', 'Interviewing', 'Offer']

function MatchBadge({ score, atsScore }) {
  return (
    <div className="flex flex-wrap items-center gap-1.5">
      <span className="match-badge"><span>{score}</span>% match</span>
      {atsScore > 0 && (
        <span className="inline-flex items-center gap-1 rounded-full border border-purple-200/80 bg-purple-50/70 px-2 py-1 text-[10px] font-semibold text-[#7C3AED]">
          <ShieldCheck size={11} />
          ATS {atsScore}
        </span>
      )}
    </div>
  )
}

function ApplicationDetails({ application, onClose }) {
  const [downloading, setDownloading] = useState(false)
  const [downloadError, setDownloadError] = useState('')

  useEffect(() => {
    function handleKeyDown(event) {
      if (event.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [onClose])

  async function handlePdfDownload() {
    setDownloadError('')
    setDownloading(true)
    try {
      await downloadResumePdf(application.id)
    } catch (err) {
      setDownloadError(err.message)
    } finally {
      setDownloading(false)
    }
  }

  return (
    <div className="modal-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) onClose() }}>
      <section className="details-modal rounded-2xl border-purple-200/70" role="dialog" aria-modal="true" aria-labelledby="details-title">
        <div className="modal-heading">
          <div>
            <span className="eyebrow">APPLICATION DETAILS</span>
            <h2 id="details-title">{application.role_title}</h2>
            <p>{application.company}</p>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={handlePdfDownload}
              disabled={downloading}
              className="primary-button !min-h-[34px] !px-3 !text-[11px]"
            >
              {downloading ? <LoaderCircle className="spin" size={14} /> : <FileDown size={14} />}
              {downloading ? 'Preparing PDF…' : 'Download ATS-Perfect PDF Resume'}
            </button>
            <button type="button" className="icon-button" onClick={onClose} aria-label="Close details"><X size={19} /></button>
          </div>
        </div>
        <div className="modal-content">
          {downloadError && <div className="notice notice-error !mt-0 !mb-3" role="alert">{downloadError}</div>}

          <div className="detail-meta">
            <MatchBadge score={application.match_score} atsScore={application.ats_resume_score} />
            <span className="status-pill">{application.status}</span>
          </div>

          <div className="detail-block">
            <div className="detail-title"><h3>Role summary</h3></div>
            <p>{application.summary || 'No role summary saved.'}</p>
          </div>

          {(application.ats_audit_notes?.length > 0 || application.ats_matched_keywords?.length > 0) && (
            <div className="detail-block">
              <h3>ATS self-check verdict</h3>
              {application.ats_matched_keywords?.length > 0 && (
                <div className="flex flex-wrap gap-1.5 mb-2.5">
                  {application.ats_matched_keywords.map((kw, idx) => (
                    <span
                      key={`${kw}-${idx}`}
                      className="inline-flex items-center gap-1 rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-0.5 text-[10px] font-medium text-emerald-700"
                    >
                      <Check size={10} /> {kw}
                    </span>
                  ))}
                </div>
              )}
              {application.ats_audit_notes?.length > 0 && (
                <ul className="m-0 p-0 list-none space-y-1.5">
                  {application.ats_audit_notes.map((note, idx) => (
                    <li key={idx} className="flex items-start gap-2 text-[11px] text-slate-600 leading-relaxed">
                      <CheckCircle2 size={13} className="text-[#7C3AED] shrink-0 mt-0.5" />
                      <span>{note}</span>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}

          {application.missing_keywords?.length > 0 && (
            <div className="detail-block">
              <h3>Keywords to highlight</h3>
              <div className="keyword-list">
                {application.missing_keywords.map((keyword, index) => (
                  <span className={`keyword-pill ${index % 2 ? 'keyword-rose' : ''}`} key={`${keyword}-${index}`}>
                    {keyword}
                  </span>
                ))}
              </div>
            </div>
          )}

          <div className="detail-block">
            <h3>Tailored resume bullets</h3>
            <div className="modal-bullets">
              {(application.tailored_bullets || []).map((bullet, index) => (
                <div className="modal-bullet" key={`${bullet}-${index}`}><p>{bullet}</p><CopyButton text={bullet} /></div>
              ))}
              {application.tailored_bullets?.length === 0 && <p className="empty-copy">No bullets were saved.</p>}
            </div>
          </div>

          <div className="detail-block">
            <h3>Cold email</h3>
            <div className="detail-copy-box"><p>{application.cold_email || 'No email saved.'}</p><CopyButton text={application.cold_email || ''} /></div>
          </div>

          <div className="detail-block">
            <h3>LinkedIn connection note</h3>
            <div className="detail-copy-box"><p>{application.linkedin_note || 'No note saved.'}</p><CopyButton text={application.linkedin_note || ''} /></div>
          </div>

          <div className="detail-block">
            <h3>Job description</h3>
            <p className="description-copy">{application.job_description || 'No job description saved.'}</p>
          </div>
        </div>
      </section>
    </div>
  )
}

// Keep tracker rows in sync with the server after status changes and deletions.
export default function TrackerView({ onApplicationsChanged }) {
  const [applications, setApplications] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [selected, setSelected] = useState(null)
  const [busyIds, setBusyIds] = useState([])

  const loadApplications = useCallback(async () => {
    try {
      const data = await getApplications()
      setApplications(data)
    } catch (requestError) {
      setError(requestError.message)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    let active = true
    getApplications()
      .then((data) => {
        if (active) setApplications(data)
      })
      .catch((requestError) => {
        if (active) setError(requestError.message)
      })
      .finally(() => {
        if (active) setLoading(false)
      })

    return () => { active = false }
  }, [])

  async function changeStatus(application, status) {
    setError('')
    setBusyIds((ids) => [...ids, application.id])
    try {
      const updated = await updateApplicationStatus(application.id, status)
      setApplications((current) => current.map((item) => item.id === updated.id ? updated : item))
      setSelected((current) => current?.id === updated.id ? updated : current)
    } catch (requestError) {
      setError(requestError.message)
    } finally {
      setBusyIds((ids) => ids.filter((id) => id !== application.id))
    }
  }

  async function removeApplication(application) {
    if (!window.confirm(`Delete the ${application.role_title} application at ${application.company}?`)) return

    setError('')
    setBusyIds((ids) => [...ids, application.id])
    try {
      await deleteApplication(application.id)
      setApplications((current) => current.filter((item) => item.id !== application.id))
      setSelected((current) => current?.id === application.id ? null : current)
      await onApplicationsChanged()
    } catch (requestError) {
      setError(requestError.message)
    } finally {
      setBusyIds((ids) => ids.filter((id) => id !== application.id))
    }
  }

  return (
    <div className="page-content tracker-page">
      <header className="page-heading tracker-heading">
        <span className="eyebrow"><BriefcaseBusiness size={14} /> YOUR OPPORTUNITY PIPELINE</span>
        <h1>Every move, <span>in one place.</span></h1>
        <p>Track application status, inspect ATS audit verdicts, and re-export tailored PDFs anytime.</p>
      </header>

      {error && (
        <div className="notice notice-error" role="alert">
          {error}
          <button type="button" onClick={() => { setError(''); setLoading(true); loadApplications() }}>Try again</button>
        </div>
      )}

      <section className="glass-card tracker-card rounded-2xl border-purple-200/70">
        <div className="tracker-card-header">
          <div><h2>Application tracker</h2><p>Your job search at a glance.</p></div>
          <span className="tracker-total">{applications.length} <small>{applications.length === 1 ? 'application' : 'applications'}</small></span>
        </div>

        {loading ? (
          <div className="loading-state"><LoaderCircle className="spin" size={22} /> Loading your applications…</div>
        ) : applications.length === 0 ? (
          <div className="empty-state">
            <span className="empty-icon"><BriefcaseBusiness size={22} /></span>
            <h3>Your next opportunity will land here.</h3>
            <p>Run Autopilot on a job description to save your match score, ATS audit, and downloadable PDF resume.</p>
          </div>
        ) : (
          <div className="application-list">
            <div className="application-list-labels"><span>ROLE &amp; COMPANY</span><span>SCORE</span><span>STATUS</span><span>ACTIONS</span></div>
            {applications.map((application) => (
              <article className="application-row transition-colors hover:bg-purple-50/30 rounded-xl px-2" key={application.id}>
                <div className="application-role">
                  <span className="company-avatar">{(application.company || '?').trim().slice(0, 1).toUpperCase()}</span>
                  <div><h3>{application.role_title}</h3><p>{application.company}</p></div>
                </div>
                <MatchBadge score={application.match_score} atsScore={application.ats_resume_score} />
                <label className="sr-only" htmlFor={`status-${application.id}`}>Status for {application.role_title} at {application.company}</label>
                <div className="status-select-wrap">
                  <select
                    id={`status-${application.id}`}
                    value={application.status}
                    onChange={(event) => changeStatus(application, event.target.value)}
                    disabled={busyIds.includes(application.id)}
                  >
                    {STATUSES.map((status) => <option key={status} value={status}>{status}</option>)}
                  </select>
                  {busyIds.includes(application.id) && <LoaderCircle className="select-spinner spin" size={13} />}
                </div>
                <div className="application-actions">
                  <button type="button" className="text-action" onClick={() => setSelected(application)}>View details <ArrowUpRight size={14} /></button>
                  <button type="button" className="icon-button delete-button" onClick={() => removeApplication(application)} disabled={busyIds.includes(application.id)} aria-label={`Delete ${application.role_title} at ${application.company}`}><Trash2 size={16} /></button>
                </div>
                <div className="application-date"><CalendarDays size={13} /> Added {application.created_at ? new Date(application.created_at).toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' }) : 'recently'}</div>
              </article>
            ))}
          </div>
        )}
      </section>

      {selected && <ApplicationDetails application={selected} onClose={() => setSelected(null)} />}
    </div>
  )
}
