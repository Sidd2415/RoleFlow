import { useEffect, useState } from 'react'
import {
  ArrowUpRight,
  Check,
  CheckCircle2,
  FileDown,
  FileText,
  FolderGit2,
  LoaderCircle,
  Mail,
  ShieldCheck,
  Sparkles,
} from 'lucide-react'
import { analyzeJob, downloadResumePdf } from '../api'
import CopyButton from './CopyButton'

const STEPS = ['Extract', 'Score', 'ATS Audit', 'Outreach']

function ScoreRing({ score, label = 'match' }) {
  const radius = 39
  const circumference = 2 * Math.PI * radius
  const offset = circumference - (Math.min(Math.max(score, 0), 100) / 100) * circumference

  return (
    <div className="score-ring" aria-label={`${label} score ${score}%`}>
      <svg viewBox="0 0 100 100" role="img" aria-hidden="true">
        <circle className="score-ring-track" cx="50" cy="50" r={radius} />
        <circle
          className="score-ring-value"
          cx="50"
          cy="50"
          r={radius}
          strokeDasharray={circumference}
          strokeDashoffset={offset}
        />
      </svg>
      <span className="score-ring-label"><strong>{score}</strong><small>{label}</small></span>
    </div>
  )
}

function OutreachCard({ title, text, count }) {
  return (
    <article className="outreach-card">
      <div className="outreach-card-heading">
        <span className="outreach-title"><Mail size={15} />{title}</span>
        <div className="outreach-actions">
          {count !== undefined && <span className="character-count">{count} chars</span>}
          <CopyButton text={text} />
        </div>
      </div>
      <p className="outreach-copy">{text || 'No outreach copy was generated.'}</p>
    </article>
  )
}

export default function AutopilotView({
  profile,
  applications,
  onOpenProfile,
  onOpenTracker,
  onApplicationSaved,
}) {
  const [company, setCompany] = useState('')
  const [roleTitle, setRoleTitle] = useState('')
  const [jobDescription, setJobDescription] = useState('')
  const [loading, setLoading] = useState(false)
  const [downloadingPdf, setDownloadingPdf] = useState(false)
  const [activeStep, setActiveStep] = useState(-1)
  const [error, setError] = useState('')
  const [result, setResult] = useState(null)

  useEffect(() => {
    if (!loading) return undefined
    const timer = window.setInterval(() => {
      setActiveStep((current) => Math.min(current + 1, STEPS.length - 1))
    }, 1000)
    return () => window.clearInterval(timer)
  }, [loading])

  async function handleSubmit(event) {
    event.preventDefault()
    if (jobDescription.trim().length < 10) {
      setError('Please enter at least 10 non-space characters in the job description.')
      return
    }

    setError('')
    setResult(null)
    setLoading(true)
    setActiveStep(0)
    try {
      const response = await analyzeJob({
        company: company.trim() || undefined,
        role_title: roleTitle.trim() || undefined,
        job_description: jobDescription.trim(),
      })
      setResult(response)
      setActiveStep(STEPS.length)
      onApplicationSaved()
    } catch (requestError) {
      setError(requestError.message)
      setActiveStep(-1)
    } finally {
      setLoading(false)
    }
  }

  async function handleDownloadPdf() {
    if (!result?.id) return
    setError('')
    setDownloadingPdf(true)
    try {
      await downloadResumePdf(result.id)
    } catch (downloadError) {
      setError(downloadError.message)
    } finally {
      setDownloadingPdf(false)
    }
  }

  const analysis = result?.analysis
  const atsScore = analysis?.ats_resume_score ?? 0
  const tailoredProjects = analysis?.tailored_resume?.project_sections || []
  const recentApplications = applications.slice(0, 2)

  return (
    <div className="page-content autopilot-page">
      <header className="workspace-heading">
        <span className="workspace-eyebrow">AUTOPILOT <i /> ADD NEW JOB</span>
        <h1>Tailor your next application.</h1>
        <p>Paste a role title and job description below. Your Master Profile is already loaded in the background.</p>
      </header>

      <div className="workspace-grid">
        <section className="workspace-card job-input-card">
          <div className="job-card-heading">
            <div>
              <span className="workspace-eyebrow">AUTOPILOT <i /> ADD NEW JOB</span>
              <h2>Tell us about the role</h2>
            </div>
            <span className="job-card-step">01 <i /> INPUT</span>
          </div>

          <form onSubmit={handleSubmit}>
            <div className="job-form-grid">
              <label className="field-label">
                Role title
                <input
                  value={roleTitle}
                  onChange={(event) => setRoleTitle(event.target.value)}
                  placeholder="e.g. Senior Full-Stack Engineer"
                  maxLength={120}
                />
              </label>
              <label className="field-label">
                Company / Website
                <input
                  value={company}
                  onChange={(event) => setCompany(event.target.value)}
                  placeholder="e.g. Stripe (stripe.com/jobs)"
                  maxLength={120}
                />
              </label>
            </div>
            <label className="field-label">
              Job description <span>Required</span>
              <textarea
                value={jobDescription}
                onChange={(event) => setJobDescription(event.target.value)}
                placeholder="Paste the responsibilities, requirements, and qualifications here..."
                minLength={10}
                required
                rows={7}
              />
            </label>
            <div className="job-form-footer">
              <span className="privacy-note"><ShieldCheck size={14} /> Self-audited against your Master Profile</span>
              <button type="submit" className="primary-button" disabled={loading}>
                {loading ? <LoaderCircle className="spin" size={16} /> : <Sparkles size={15} />}
                {loading ? 'Generating your tailored PDF…' : 'Generate Tailored PDF'}
                {!loading && <ArrowUpRight size={15} />}
              </button>
            </div>
          </form>

          {(loading || result) && (
            <div className={`stepper ${result ? 'stepper-complete' : ''}`} aria-live="polite">
              {STEPS.map((step, index) => {
                const isComplete = result ? true : index < activeStep
                const isActive = !result && index === activeStep
                return (
                  <div key={step} className={`step-item ${isComplete ? 'is-complete' : ''} ${isActive ? 'is-active' : ''}`}>
                    <span className="step-number">{isComplete ? <Check size={13} /> : `0${index + 1}`}</span>
                    <span>{step}</span>
                    {index < STEPS.length - 1 && <span className="step-line" />}
                  </div>
                )
              })}
            </div>
          )}
        </section>

        <aside className="workspace-sidebar">
          <article className="workspace-card profile-summary-card">
            <div className="sidebar-card-heading">
              <span className="workspace-eyebrow">PROFILE LOADED</span>
              <button type="button" className="sidebar-link" onClick={onOpenProfile}>Edit in menu</button>
            </div>
            <h2>{profile.full_name}</h2>
            <p className="profile-summary-headline">{profile.headline}</p>
            <div className="profile-skill-list">
              {profile.skills.slice(0, 5).map((skill) => <span key={skill}>{skill}</span>)}
              {profile.skills.length === 0 && <span className="profile-skills-empty">Add core skills in your profile.</span>}
            </div>
          </article>

          <article className="workspace-card recent-tracker-card">
            <div className="sidebar-card-heading">
              <span className="workspace-eyebrow">RECENT TRACKED SITES</span>
              <button type="button" className="sidebar-link" onClick={onOpenTracker}>
                View all{applications.length > 0 ? ` (${applications.length})` : ''}
              </button>
            </div>
            {recentApplications.length ? (
              <div className="recent-application-list">
                {recentApplications.map((application) => (
                  <button
                    type="button"
                    className="recent-application-row"
                    key={application.id}
                    onClick={onOpenTracker}
                  >
                    <span><strong>{application.company}</strong><small>{application.role_title}</small></span>
                    <span className="recent-application-score">{application.match_score}%</span>
                  </button>
                ))}
              </div>
            ) : (
              <p className="recent-applications-empty">Your saved applications and match scores will appear here.</p>
            )}
          </article>
        </aside>
      </div>

      {error && <div className="notice notice-error" role="alert">{error}</div>}

      {analysis && (
        <section className="results-section" aria-live="polite">
          <div className="results-heading">
            <div>
              <span className="workspace-eyebrow">YOUR AUTOPILOT BRIEF</span>
              <h2>Ready for your next conversation.</h2>
            </div>
            <button type="button" onClick={handleDownloadPdf} disabled={downloadingPdf} className="primary-button">
              {downloadingPdf ? <LoaderCircle className="spin" size={15} /> : <FileDown size={15} />}
              {downloadingPdf ? 'Generating PDF…' : 'Download ATS-Perfect PDF Resume'}
            </button>
          </div>

          <article className="workspace-card match-result-card">
            <ScoreRing score={analysis.match_score} />
            <div className="match-result-summary">
              <span className="workspace-eyebrow">{result.company} <i /> {result.role_title}</span>
              <h2>{analysis.match_score >= 75 ? 'A strong match.' : analysis.match_score >= 50 ? 'A promising stretch role.' : 'A challenging pivot.'}</h2>
              <p>{analysis.summary}</p>
              {analysis.missing_keywords?.length > 0 && (
                <div className="result-keyword-group">
                  <span className="mini-label">KEYWORDS TO BRING FORWARD</span>
                  <div className="keyword-list">
                    {analysis.missing_keywords.map((keyword, index) => (
                      <span className="keyword-pill" key={`${keyword}-${index}`}>{keyword}</span>
                    ))}
                  </div>
                </div>
              )}
            </div>
          </article>

          <article className="workspace-card ats-audit-card">
            <div className="ats-audit-heading">
              <div>
                <span className="workspace-eyebrow">SELF-CHECKED AGAINST THE ROLE</span>
                <h2><ShieldCheck size={17} /> ATS resume score: {atsScore}/100</h2>
              </div>
              <button type="button" onClick={handleDownloadPdf} disabled={downloadingPdf} className="secondary-button">
                <FileDown size={15} /> Export PDF
              </button>
            </div>
            <div className="ats-audit-columns">
              <div>
                <span className="mini-label">MATCHED ATS KEYWORDS</span>
                <div className="keyword-list">
                  {analysis.ats_matched_keywords?.length
                    ? analysis.ats_matched_keywords.map((keyword) => (
                      <span className="ats-keyword-pill" key={keyword}><Check size={12} />{keyword}</span>
                    ))
                    : <p className="empty-copy">No explicit keyword matches logged yet.</p>}
                </div>
              </div>
              <div>
                <span className="mini-label">ATS QUALITY VERDICT</span>
                {analysis.ats_audit_notes?.length ? (
                  <ul className="audit-notes">
                    {analysis.ats_audit_notes.map((note, index) => (
                      <li key={`${note}-${index}`}><CheckCircle2 size={14} />{note}</li>
                    ))}
                  </ul>
                ) : <p className="empty-copy">Single-column ATS formatting verified.</p>}
              </div>
            </div>
          </article>

          <div className="result-grid">
            <article className="workspace-card result-content-card">
              <div className="result-card-heading">
                <span className="result-card-icon"><FileText size={17} /></span>
                <div><h3>Tailored resume bullets</h3><p>Make your experience speak to this role.</p></div>
                <span className="count-badge">{analysis.tailored_bullets?.length || 0}</span>
              </div>
              <div className="bullet-list">
                {(analysis.tailored_bullets || []).map((bullet, index) => (
                  <div className="bullet-row" key={`${bullet}-${index}`}>
                    <span className="bullet-dot">{String(index + 1).padStart(2, '0')}</span>
                    <p>{bullet}</p>
                    <CopyButton text={bullet} />
                  </div>
                ))}
              </div>
              {tailoredProjects.length > 0 && (
                <div className="tailored-projects">
                  <h3><FolderGit2 size={15} /> Included project highlights</h3>
                  {tailoredProjects.map((project, index) => (
                    <p key={`${project.name}-${index}`}><strong>{project.name}</strong>{project.bullets?.length ? ` — ${project.bullets.join(' ')}` : ''}</p>
                  ))}
                </div>
              )}
            </article>
            <article className="workspace-card result-content-card">
              <div className="result-card-heading">
                <span className="result-card-icon"><Mail size={17} /></span>
                <div><h3>Warm up the introduction</h3><p>Thoughtful outreach, ready when you are.</p></div>
              </div>
              <div className="outreach-stack">
                <OutreachCard title="Cold email" text={analysis.cold_email} />
                <OutreachCard
                  title="LinkedIn connection note"
                  text={analysis.linkedin_note}
                  count={analysis.linkedin_note?.length || 0}
                />
              </div>
            </article>
          </div>
        </section>
      )}
    </div>
  )
}
