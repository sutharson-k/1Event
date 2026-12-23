import { useState } from 'react'
import { Button, ButtonLink, EmptyState, ErrorState, Skeleton, Table } from '../../components/ui'
import { ApiError, api } from '../../services/api'
import { formatDate } from '../../services/format'
import { useQuery } from '../../services/useQuery'
import { errorText, getAll } from './lib'
import type { Certificate } from './types'
import styles from './student.module.scss'

export default function Certificates() {
  const list = useQuery('me/certificates', () => getAll<Certificate>('/me/certificates'))
  return (
    <div className={styles.page}>
      <header className={styles.head}><h1>Certificates</h1></header>
      {list.error ? <ErrorState error={list.error} onRetry={list.reload} />
        : !list.data ? <Skeleton height={200} />
          : (
            <Table
              caption="Your certificates"
              rows={list.data}
              rowKey={(row) => row.id}
              empty={<EmptyState title="No certificates yet" body="They appear here after you attend an event that gives certificates." action={<ButtonLink to="/events">Browse events</ButtonLink>} />}
              columns={[
                { key: 'event', header: 'Event', render: (row) => row.event.title },
                { key: 'code', header: 'Certificate code', render: (row) => <span className={styles.code}>{row.certificateCode}</span> },
                { key: 'registration', header: 'Registration code', render: (row) => <span className={styles.code}>{row.registrationCode}</span> },
                { key: 'issued', header: 'Issued', render: (row) => (row.issuedAt ? formatDate(row.issuedAt) : 'Not issued yet') },
                { key: 'file', header: 'File', render: (row) => <DownloadPdf certificate={row} /> },
              ]}
            />
          )}
    </div>
  )
}

function DownloadPdf({ certificate }: { certificate: Certificate }) {
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState<string | null>(null)

  async function open() {
    setBusy(true)
    setProblem(null)
    try {
      // The link lasts two minutes, so it is requested on each click and never kept.
      const { url } = await api.get<{ url: string }>(`/me/certificates/${certificate.id}/file`)
      window.location.assign(url)
    } catch (error) {
      setProblem(error instanceof ApiError && error.status === 404 ? 'This certificate file is not available.' : errorText(error))
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <Button size="sm" variant="secondary" loading={busy} aria-label={`Download PDF for ${certificate.event.title}`} onClick={open}>Download PDF</Button>
      {problem && <p role="alert" className={styles.warn}>{problem}</p>}
    </>
  )
}
