import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { authorized, type Account } from '../auth/session'
import { collect, labels, type Course, type Member } from './api'
import { Pending } from './shared'
import { roleNames } from './navigation'

type Progress = {
  course_id: string
  title: string
  progress_percent: number | null
  required: number
  mastered: number
}
function StudentCards() {
  const courses = useQuery({
    queryKey: ['dashboard', 'progress'],
    queryFn: () => collect<Progress>('/analytics/student/overview'),
  })
  const access = useQuery({ queryKey: ['memberships'], queryFn: () => collect<Member>('/enrollments') })
  if (courses.isError || !courses.data) return <Pending query={courses} />
  if (access.isError || !access.data) return <Pending query={access} />
  const completed = new Set(access.data.filter((m) => m.completed_at).map((m) => m.course_id))
  if (!courses.data.length)
    return <p className="sheet">Пока нет активных дисциплин. Подключитесь по коду преподавателя.</p>
  return (
    <div className="catalog">
      {courses.data.map((c) => (
        <Link className="sheet course" key={c.course_id} to={'/student/courses/' + c.course_id}>
          <span className="chip active">{completed.has(c.course_id) ? 'Повторение' : 'В обучении'}</span>
          <h2>{c.title}</h2>
          <div>
            <progress aria-label={'Прогресс · ' + c.title} max={100} value={c.progress_percent ?? 0} />
            <small>
              Освоено {c.mastered} · осталось {c.required - c.mastered}
            </small>
          </div>
          <strong>{c.progress_percent ?? 0}% · Открыть →</strong>
        </Link>
      ))}
    </div>
  )
}

function TeacherCard({ course: c }: { course: Course }) {
  const path = '/courses/' + c.id
  const stats = useQuery({
    queryKey: ['stats', c.id],
    queryFn: () => authorized<{ active_students: number; topics: number }>(path + '/statistics'),
  })
  return (
    <section className="sheet course">
      <span className={'chip ' + c.status}>{labels[c.status]}</span>
      <h2>
        <Link to={'/teacher' + path + '/curriculum'}>{c.title}</Link>
      </h2>
      {stats.isError || !stats.data ? (
        <Pending query={stats} />
      ) : (
        <p>
          Студентов · {stats.data.active_students}　Тем · {stats.data.topics}
        </p>
      )}
      <div className="actions">
        {['reviews', 'analytics'].map((tab, i) => (
          <Link key={tab} to={'/teacher' + path + '/' + tab}>
            {i ? 'Аналитика' : 'Работы'}
          </Link>
        ))}
      </div>
    </section>
  )
}

function TeacherCards() {
  const courses = useQuery({ queryKey: ['catalog'], queryFn: () => collect<Course>('/courses') })
  if (courses.isError || !courses.data) return <Pending query={courses} />
  if (!courses.data.length) return <p className="sheet">Создайте первую дисциплину и добавьте темы.</p>
  return (
    <div className="catalog">
      {courses.data.map((c) => (
        <TeacherCard key={c.id} course={c} />
      ))}
    </div>
  )
}

export function Staff() {
  const staff = useQuery({ queryKey: ['teachers'], queryFn: () => collect<Account>('/admin/teachers') })
  return (
    <>
      <header className="heading">
        <h1>Преподаватели</h1>
        <Link to="/admin/users">Пригласить преподавателя →</Link>
      </header>
      <section className="sheet">
        <h2>Действующие преподаватели</h2>
        {staff.isError || !staff.data ? (
          <Pending query={staff} />
        ) : staff.data.length ? (
          staff.data.map((t) => (
            <div className="line" key={t.id}>
              <div>
                <b>
                  {t.first_name} {t.last_name}
                </b>
                <small>{t.email}</small>
                <small>{t.id}</small>
              </div>
              <Link to={'/admin/users?id=' + t.id}>Управление доступом</Link>
            </div>
          ))
        ) : (
          <p>Нет подтверждённых преподавателей.</p>
        )}
      </section>
    </>
  )
}

export default function Dashboard({ user }: { user: Account }) {
  const admin = user.role === 'admin'
  return (
    <>
      <header className="heading">
        <div>
          <small>{roleNames[user.role]}</small>
          <h1>Здравствуйте, {user.first_name}!</h1>
        </div>
        {!admin && (
          <Link className="solid" to={'/' + user.role + '/courses'}>
            {user.role === 'teacher' ? 'Создать дисциплину' : 'Подключиться по коду'}
          </Link>
        )}
      </header>
      {admin ? (
        <div className="catalog">
          {[
            ['users', 'Пользователи', 'Приглашения, роли и доступ по ID'],
            ['teachers', 'Преподаватели', 'Подтверждённые учётные записи'],
            ['courses', 'Дисциплины', 'Владельцы и передача дисциплин'],
          ].map(([path, title, hint]) => (
            <Link key={path} to={'/admin/' + path} className="sheet course">
              <h2>{title}</h2>
              <p>{hint}</p>
              <strong>Открыть →</strong>
            </Link>
          ))}
        </div>
      ) : (
        <>
          <div className="heading">
            <h2>Мои дисциплины</h2>
            <Link to={'/' + user.role + '/courses'}>Все дисциплины →</Link>
          </div>
          {user.role === 'teacher' ? <TeacherCards /> : <StudentCards />}
        </>
      )}
    </>
  )
}
