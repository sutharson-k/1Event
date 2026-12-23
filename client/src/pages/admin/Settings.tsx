import { useState } from 'react'
import { Button, Card, Checkbox, ErrorState, Field, Input, Skeleton, Textarea, useToast } from '../../components/ui'
import { api } from '../../services/api'
import { useQuery } from '../../services/useQuery'
import type { List } from '../../types/api'
import { LeaveDialog } from '../student/LeaveDialog'
import { errorText, useUnsavedChanges } from '../student/lib'
import { plain } from './context'
import { PageHead } from './shared/PageHead'
import styles from './shared/shared.module.scss'
import type { Setting } from './types'

/** Settings the public site footer reads. Always public. */
const KNOWN: { key: string; label: string; long?: boolean }[] = [
  { key: 'college_name', label: 'College name' },
  { key: 'address', label: 'Address', long: true },
  { key: 'contact_email', label: 'Contact email' },
  { key: 'contact_phone', label: 'Contact phone' },
]

export default function Settings() {
  const settings = useQuery('admin/settings', () => api.get<List<Setting>>('/admin/settings'))
  return (
    <div className={styles.page}>
      <PageHead title="Settings" body="College details and site settings." />
      {settings.error ? <ErrorState error={settings.error} onRetry={settings.reload} />
        : !settings.data ? <Skeleton height={320} />
          : <Editor initial={settings.data.items} />}
    </div>
  )
}

function Editor({ initial }: { initial: Setting[] }) {
  const toast = useToast()
  const [saved, setSaved] = useState(initial)
  const [draft, setDraft] = useState(initial)
  const [newKey, setNewKey] = useState('')
  const [keyError, setKeyError] = useState<string>()
  const [busy, setBusy] = useState(false)
  const changed = draft.filter((item) => {
    const before = saved.find((other) => other.key === item.key)
    return !before ? !!item.value : before.value !== item.value || before.isPublic !== item.isPublic
  })
  const blocker = useUnsavedChanges(changed.length > 0)
  const get = (key: string) => draft.find((item) => item.key === key)
  const known = new Set(KNOWN.map((item) => item.key))

  function set(key: string, patch: Partial<Setting>) {
    setDraft((all) => (all.some((item) => item.key === key)
      ? all.map((item) => (item.key === key ? { ...item, ...patch } : item))
      : [...all, { key, value: null, isPublic: known.has(key), ...patch }]))
  }

  function add() {
    const key = newKey.trim()
    if (!/^[A-Za-z][A-Za-z0-9_.-]{0,79}$/.test(key)) return setKeyError('Start with a letter. Use letters, numbers, dots, dashes and underscores.')
    if (get(key) || known.has(key)) return setKeyError('This setting already exists.')
    set(key, { value: '' })
    setNewKey('')
  }

  async function save() {
    setBusy(true)
    try {
      const result = await api.put<List<Setting>>('/admin/settings', { items: changed.map((item) => ({ ...item, value: item.value?.trim() || null })) })
      setSaved(result.items)
      setDraft(result.items)
      toast('Settings saved.', 'success')
    } catch (error) {
      toast(errorText(error), 'error')
    } finally {
      setBusy(false)
    }
  }

  const others = draft.filter((item) => !known.has(item.key))
  return (
    <>
      <Card className={styles.stack}>
        <div>
          <h2>College details</h2>
          <p className={styles.muted}>Shown in the footer of the public site.</p>
        </div>
        {KNOWN.map(({ key, label, long }) => {
          const Control = long ? Textarea : Input
          return (
            <Field key={key} label={label} hint={get(key) && !get(key)?.isPublic ? 'Not public at the moment. Saving a change makes it public.' : undefined}>
              <Control value={get(key)?.value ?? ''} maxLength={10000} onChange={(event: { target: { value: string } }) => set(key, { value: event.target.value, isPublic: true })} />
            </Field>
          )
        })}
      </Card>
      <Card className={styles.stack}>
        <h2>Other settings</h2>
        {others.length === 0 && <p className={styles.muted}>None yet.</p>}
        {others.map((item) => (
          <div key={item.key} className={styles.stackTight}>
            <Field label={plain(item.key)} hint={`Key: ${item.key}`}>
              <Textarea rows={2} value={item.value ?? ''} maxLength={10000} onChange={(event) => set(item.key, { value: event.target.value })} />
            </Field>
            <Checkbox label={`Anyone can read ${item.key}`} checked={item.isPublic} onChange={(event) => set(item.key, { isPublic: event.target.checked })} />
          </div>
        ))}
        <div className={styles.filters}>
          <Field label="New setting key" error={keyError}><Input value={newKey} onChange={(event) => { setNewKey(event.target.value); setKeyError(undefined) }} /></Field>
          <Button variant="secondary" onClick={add}>Add setting</Button>
        </div>
      </Card>
      <div className={styles.saveBar}>
        <Button loading={busy} disabled={changed.length === 0} onClick={save}>Save settings</Button>
        <span role="status">{changed.length > 0 ? 'Changes not saved' : ''}</span>
      </div>
      <LeaveDialog blocker={blocker} what="settings" />
    </>
  )
}
