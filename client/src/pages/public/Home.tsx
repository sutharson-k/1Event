import { Link } from 'react-router'
import { EventBrowser } from '../../components/public/EventBrowser'
import { Hero, HeroSkeleton } from '../../components/public/Hero'
import { PastShow } from '../../components/public/PastShow'
import { DepartmentGrid } from '../../components/public/DepartmentGrid'
import { ErrorState, Skeleton } from '../../components/ui'
import { api } from '../../services/api'
import { useQuery } from '../../services/useQuery'
import type { Home as HomeData } from '../../types/api'
import styles from './public.module.scss'

export function Home() {
  const home = useQuery('home', () => api.get<HomeData>('/home'))
  return (
    <>
      <title>RMKCET Event Hub</title>
      {home.data ? (
        <Hero show={home.data.hero} />
      ) : home.error ? (
        <div className={styles.page}>
          <h1>RMKCET Event Hub</h1>
          <ErrorState error={home.error} onRetry={home.reload} />
        </div>
      ) : (
        <HeroSkeleton />
      )}

      <section className={styles.section} aria-labelledby="upcoming">
        <div className={styles.head}>
          <h2 id="upcoming">Upcoming events</h2>
          <Link to="/events">See all upcoming events</Link>
        </div>
        <EventBrowser timing="upcoming" pageSize={6} />
      </section>

      <section className={styles.section} aria-labelledby="past">
        <div className={styles.head}>
          <h2 id="past">Past events</h2>
          <Link to="/past-events">See all past events</Link>
        </div>
        {home.data ? (
          <PastShow show={home.data.past} />
        ) : home.error ? (
          <ErrorState error={home.error} onRetry={home.reload} />
        ) : (
          <Skeleton height="clamp(320px, 56vw, 620px)" />
        )}
      </section>

      <section className={styles.section} aria-labelledby="departments">
        <div className={styles.head}><h2 id="departments">Departments</h2></div>
        <DepartmentGrid />
      </section>
    </>
  )
}
