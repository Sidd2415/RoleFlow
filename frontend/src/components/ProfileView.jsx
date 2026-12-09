import { useEffect, useState } from 'react'
import { Check, LoaderCircle, Plus, Save, Trash2, UserRound } from 'lucide-react'
import { getProfile, saveProfile } from '../api'

const EMPTY_PROFILE = {
  id: null,
  full_name: '',
  headline: '',
  target_roles: '',
  skills: [],
  projects: [],
  experiences: [],
  resume_text: '',
}

function normalizeProfile(data) {
  return {
    ...EMPTY_PROFILE,
    ...data,
    skills: Array.isArray(data?.skills) ? data.skills : [],
    projects: Array.isArray(data?.projects) ? data.projects : [],
    experiences: Array.isArray(data?.experiences) ? data.experiences : [],
  }
}

function createProject(project = {}) {
  return {
    name: project.name || '',
    role: project.role || '',
    tech_stack: project.tech_stack || '',
    description: project.description || '',
  }
}

function createExperience(experience = {}) {
  return {
    job_title: experience.job_title || '',
    description: experience.description || '',
  }
}

export default function ProfileView({
  initialProfile,
  onSaved,
  onCancel,
  setupMode = false,
}) {
  const [profile, setProfile] = useState(() => normalizeProfile(initialProfile || EMPTY_PROFILE))
  const [skillsText, setSkillsText] = useState((initialProfile?.skills || []).join(', '))
  const [projects, setProjects] = useState(() => (
    initialProfile?.projects?.length ? initialProfile.projects.map(createProject) : [createProject()]
  ))
  const [experiences, setExperiences] = useState(() => (
    (initialProfile?.experiences || []).map(createExperience)
  ))
  const [loading, setLoading] = useState(!initialProfile)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [saved, setSaved] = useState(false)

  useEffect(() => {
    let active = true

    async function loadProfile() {
      try {
        const data = initialProfile || await getProfile()
        if (!active) return
        const normalized = normalizeProfile(data)
        setProfile(normalized)
        setSkillsText(normalized.skills.join(', '))
        setProjects(normalized.projects.length ? normalized.projects.map(createProject) : [createProject()])
        setExperiences(normalized.experiences.map(createExperience))
      } catch (requestError) {
        if (active) setError(requestError.message)
      } finally {
        if (active) setLoading(false)
      }
    }

    loadProfile()
    return () => { active = false }
  }, [initialProfile])

  function updateField(field, value) {
    setProfile((current) => ({ ...current, [field]: value }))
    setSaved(false)
  }

  function updateProject(index, field, value) {
    setProjects((current) => current.map((project, itemIndex) => (
      itemIndex === index ? { ...project, [field]: value } : project
    )))
    setSaved(false)
  }

  function updateExperience(index, field, value) {
    setExperiences((current) => current.map((experience, itemIndex) => (
      itemIndex === index ? { ...experience, [field]: value } : experience
    )))
    setSaved(false)
  }

  async function handleSave(event) {
    event.preventDefault()
    setError('')
    setSaved(false)
    setSaving(true)

    const skills = skillsText.split(',').map((skill) => skill.trim()).filter(Boolean)
    const savedProjects = projects.map(createProject)
    const savedExperiences = experiences.map(createExperience)

    try {
      const updatedProfile = normalizeProfile(await saveProfile({
        ...profile,
        skills,
        projects: savedProjects,
        experiences: savedExperiences,
      }))
      setProfile(updatedProfile)
      setSkillsText(updatedProfile.skills.join(', '))
      setProjects(updatedProfile.projects.length ? updatedProfile.projects.map(createProject) : [createProject()])
      setExperiences(updatedProfile.experiences.map(createExperience))
      if (onSaved) {
        onSaved(updatedProfile)
      } else {
        setSaved(true)
        window.setTimeout(() => setSaved(false), 3500)
      }
    } catch (requestError) {
      setError(requestError.message)
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className={`page-content profile-page ${setupMode ? 'setup-profile-page' : ''}`}>
      {!setupMode && (
        <header className="workspace-heading">
          <span className="workspace-eyebrow">YOUR CAREER FOUNDATION</span>
          <h1>Master profile &amp; projects</h1>
          <p>Keep your experience current so every tailored resume stays grounded in your real work.</p>
        </header>
      )}

      {error && <div className="notice notice-error" role="alert">{error}</div>}
      {saved && (
        <div className="notice notice-success" role="status">
          <Check size={16} /> Profile saved. Your latest details will be used in future applications.
        </div>
      )}

      <form className="profile-form-layout" onSubmit={handleSave}>
        {loading ? (
          <div className="workspace-card profile-form-card loading-state"><LoaderCircle className="spin" size={22} /> Loading your profile…</div>
        ) : (
          <>
            <article className="workspace-card profile-form-card profile-foundation-card">
              <header className="profile-form-heading">
                <span className="profile-form-icon"><UserRound size={20} /></span>
                <div>
                  <h2>{setupMode ? 'Your career foundation' : 'Profile details'}</h2>
                  <p>{setupMode ? 'A few details help RoleFlow tailor your next application.' : 'Update the details Autopilot uses for matching.'}</p>
                </div>
                <span className="profile-private-label">PRIVATE BY DESIGN</span>
              </header>

              <div className="profile-editor-grid">
                <label className="field-label">
                  Full name
                  <input
                    required={setupMode}
                    value={profile.full_name}
                    onChange={(event) => updateField('full_name', event.target.value)}
                    placeholder="e.g. Siddharth Khosla"
                    maxLength={120}
                  />
                </label>
                <label className="field-label">
                  Headline
                  <input
                    required={setupMode}
                    value={profile.headline}
                    onChange={(event) => updateField('headline', event.target.value)}
                    placeholder="e.g. Full-Stack & Applied AI Engineer"
                    maxLength={180}
                  />
                </label>
                <label className="field-label">
                  Target roles
                  <input
                    required={setupMode}
                    value={profile.target_roles}
                    onChange={(event) => updateField('target_roles', event.target.value)}
                    placeholder="e.g. Full Stack Engineer, Backend Developer"
                    maxLength={240}
                  />
                </label>
                <label className="field-label">
                  Core skills
                  <input
                    required={setupMode}
                    value={skillsText}
                    onChange={(event) => { setSkillsText(event.target.value); setSaved(false) }}
                    placeholder="e.g. Python, FastAPI, React, Tailwind CSS, SQL"
                  />
                </label>
                <label className="field-label field-full">
                  Base resume / experience summary
                  <textarea
                    required={setupMode}
                    value={profile.resume_text}
                    onChange={(event) => updateField('resume_text', event.target.value)}
                    placeholder="Summarize your experience, education, achievements, and shipped work."
                    rows={5}
                  />
                </label>
              </div>
            </article>

            <article className="workspace-card profile-form-card profile-projects-card">
              <section className="project-editor profile-repeaters">
                <div>
                  <span className="workspace-eyebrow">SHIPPED PROJECTS</span>
                  <h3>What have you built?</h3>
                  <p>Add each project with a description. You can add or remove projects any time.</p>
                </div>
                <div className="repeat-entry-list">
                  {projects.map((project, index) => (
                    <article className="repeat-entry-card" key={`project-${index}`}>
                      <div className="repeat-entry-heading">
                        <span>PROJECT {String(index + 1).padStart(2, '0')}</span>
                        <button
                          type="button"
                          className="remove-entry-button"
                          onClick={() => {
                            setProjects((current) => current.filter((_, itemIndex) => itemIndex !== index))
                            setSaved(false)
                          }}
                          aria-label={`Remove project ${index + 1}`}
                        >
                          <Trash2 size={14} /> Remove
                        </button>
                      </div>
                      <div className="profile-editor-grid project-field-grid">
                        <label className="field-label">
                          Your projects
                          <input
                            value={project.name}
                            onChange={(event) => updateProject(index, 'name', event.target.value)}
                            placeholder="e.g. XYZ App"
                            maxLength={140}
                          />
                        </label>
                        <label className="field-label">
                          Describe your project
                          <textarea
                            value={project.description}
                            onChange={(event) => updateProject(index, 'description', event.target.value)}
                            placeholder="Describe what the project does, what you built, and its impact."
                            rows={3}
                          />
                        </label>
                      </div>
                    </article>
                  ))}
                </div>
                <footer className="profile-project-footer">
                  <button
                    type="button"
                    className="secondary-button add-entry-button"
                    onClick={() => setProjects((current) => [...current, createProject()])}
                  >
                    <Plus size={15} /> Add another project
                  </button>
                  {setupMode && <span className="profile-private-label">Your data stays private</span>}
                </footer>
              </section>

              <section className="project-editor profile-repeaters experience-editor">
                <div>
                  <span className="workspace-eyebrow">WORK EXPERIENCE</span>
                  <h3>Your roles and impact</h3>
                  <p>Add multiple roles. Each experience is saved to your profile for future tailoring.</p>
                </div>
                {experiences.length > 0 && (
                  <div className="repeat-entry-list">
                    {experiences.map((experience, index) => (
                      <article className="repeat-entry-card" key={`experience-${index}`}>
                        <div className="repeat-entry-heading">
                          <span>EXPERIENCE {String(index + 1).padStart(2, '0')}</span>
                          <button
                            type="button"
                            className="remove-entry-button"
                            onClick={() => {
                              setExperiences((current) => current.filter((_, itemIndex) => itemIndex !== index))
                              setSaved(false)
                            }}
                            aria-label={`Remove experience ${index + 1}`}
                          >
                            <Trash2 size={14} /> Remove
                          </button>
                        </div>
                        <label className="field-label">
                          Job title
                          <input
                            value={experience.job_title}
                            onChange={(event) => updateExperience(index, 'job_title', event.target.value)}
                            placeholder="e.g. Software Engineer"
                            maxLength={140}
                          />
                        </label>
                        <label className="field-label">
                          Job description
                          <textarea
                            value={experience.description}
                            onChange={(event) => updateExperience(index, 'description', event.target.value)}
                            placeholder="Describe your responsibilities, accomplishments, and impact."
                            rows={4}
                          />
                        </label>
                      </article>
                    ))}
                  </div>
                )}
                <button
                  type="button"
                  className="secondary-button add-entry-button"
                  onClick={() => setExperiences((current) => [...current, createExperience()])}
                >
                  <Plus size={15} /> Add another experience
                </button>
              </section>

              <footer className="profile-save-row profile-project-save-row">
                <p>{setupMode ? 'You can edit these details later from your account menu.' : 'Saved privately to your RoleFlow workspace.'}</p>
                <div className="profile-save-actions">
                  {onCancel && (
                    <button className="secondary-button" type="button" onClick={onCancel}>
                      Cancel
                    </button>
                  )}
                  <button className="primary-button profile-submit" type="submit" disabled={saving}>
                    {saving ? <LoaderCircle className="spin" size={16} /> : saved ? <Check size={16} /> : <Save size={16} />}
                    {saving ? 'Saving…' : setupMode ? 'Save Profile & Continue' : saved ? 'Profile saved' : 'Save Profile'}
                  </button>
                </div>
              </footer>
            </article>
          </>
        )}
      </form>
    </div>
  )
}
