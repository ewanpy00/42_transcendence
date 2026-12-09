
import { useEffect, useState } from 'react'
import type { SubmitEvent } from 'react'
import { Input } from '../components/ui/Input'
import { Select } from '../components/ui/Select'
import { Button } from '../components/ui/Button'
import { useAuth } from '../features/auth'
import { getMyProfile, updateMyProfile, getLanguages } from '../api/profile'
import type { Language } from '../api/profile'
import { useNavigate } from 'react-router-dom'

type ProfileForm = {
  username: string
  role: '' | 'teacher' | 'student'
  birth_date: string
  gender: '' | 'male' | 'female' | 'other'
  language: string
  bio: string
}

function ProfilePage() {
  const { getAccessToken } = useAuth()
  const navigate = useNavigate()
  const [form, setForm] = useState<ProfileForm>({
    username: '',
    role: '',
    birth_date: '',
    gender: '',
    language: '',
    bio: '',
  })

  const [languages, setLanguages] = useState<Language[]>([])
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [message, setMessage] = useState('')
  const [wasComplete, setWasComplete] = useState<boolean | null>(null)

  function updateField<K extends keyof ProfileForm>(
    field: K,
    value: ProfileForm[K]
  ) {
    setForm(previous => ({ ...previous, [field]: value }))
  }

  useEffect(() => {
    let active = true

    async function loadProfile() {
      try {
        const token = await getAccessToken()
        if (!token) throw new Error('Please log in again.')

        const [profile, languageOptions] = await Promise.all([
          getMyProfile(token),
          getLanguages(),
        ])

        if (!active) return

        setLanguages(languageOptions)
		setWasComplete(profile.profile_complete)
        setForm({
          username: profile.username,
          role: profile.role ?? '',
          birth_date: profile.birth_date ?? '',
          gender: profile.gender ?? '',
          language: profile.language ?? '',
          bio: profile.bio ?? '',
        })
      } catch (error) {
        if (active) {
          setMessage(
            error instanceof Error ? error.message : 'Could not load profile.'
          )
        }
      } finally {
        if (active) setLoading(false)
      }
    }

    void loadProfile()

    return () => {
      active = false
    }
  }, [getAccessToken])

  async function handleSave(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault()
    setMessage('')

    if (!form.role || !form.gender || !form.birth_date || !form.language) {
      setMessage('Please complete all required fields.')
      return
    }

    setSaving(true)

    try {
      const token = await getAccessToken()
      if (!token) throw new Error('Please log in again.')

      const updated = await updateMyProfile(token, {
        username: form.username.trim(),
        role: form.role,
        birth_date: form.birth_date,
        gender: form.gender,
        language: form.language,
        bio: form.bio,
      })



	if (updated.profile_complete && wasComplete === false) {
	  navigate('/dashboard', { replace: true })
	} else {
	  setMessage(
	    updated.profile_complete
	      ? 'Profile saved successfully!'
	      : 'Profile saved, but some details are still missing.'
	  )
	}

    } catch (error) {
      setMessage(
        error instanceof Error ? error.message : 'Could not save profile.'
      )
    } finally {
      setSaving(false)
    }
  }

  if (loading) return <p>Loading profile...</p>

  return (
    <section>
      <h1>My Profile</h1>
      <p>Set up or edit your information.</p>

      <form onSubmit={handleSave}>
        <Input
          id="username"
          label="Username"
          value={form.username}
          onChange={event => updateField('username', event.target.value)}
          required
        />

        <Select
          id="role"
          label="I am a"
          value={form.role}
          onChange={event =>
            updateField('role', event.target.value as ProfileForm['role'])
          }
          options={[
            { value: '', label: 'Choose a role' },
            { value: 'teacher', label: 'Teacher' },
            { value: 'student', label: 'Student' },
          ]}
          required
        />

        <Input
          id="birth_date"
          label="Date of birth"
          type="date"
          value={form.birth_date}
          onChange={event => updateField('birth_date', event.target.value)}
          required
        />

        <Select
          id="gender"
          label="Gender"
          value={form.gender}
          onChange={event =>
            updateField('gender', event.target.value as ProfileForm['gender'])
          }
          options={[
            { value: '', label: 'Choose a gender' },
            { value: 'male', label: 'Male' },
            { value: 'female', label: 'Female' },
            { value: 'other', label: 'Other' },
          ]}
          required
        />

        <Select
          id="language"
          label="Language"
          value={form.language}
          onChange={event => updateField('language', event.target.value)}
          options={[
            { value: '', label: 'Choose a language' },
            ...languages.map(language => ({
              value: language.code,
              label: language.name,
            })),
          ]}
          required
        />

        <label htmlFor="bio">About me</label>
        <textarea
          id="bio"
          maxLength={500}
          value={form.bio}
          onChange={event => updateField('bio', event.target.value)}
          placeholder="Tell us a little about yourself..."
        />

        <p>
          <Button type="submit" disabled={saving}>
            {saving ? 'Saving...' : 'Save profile'}
          </Button>
        </p>
      </form>

      <p role="status">{message}</p>
    </section>
  )
}

export default ProfilePage
