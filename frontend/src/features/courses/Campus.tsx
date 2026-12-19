import { Shell, Missing } from './Shell'
import Dashboard, { Staff } from './Dashboard'
import { studentTabs, teacherTabs, validId } from './navigation'
import { CourseReport, Inbox, Profile as StudentReport, Overview } from './Reports'
import Trajectory from './Trajectory'
import { History, TestPage } from './Tests'
import { Reviews } from './Work'
import { lazy, Suspense, useState } from 'react'
import {
  BrowserRouter,
  Link,
  NavLink,
  Navigate,
  Route,
  Routes,
  useNavigate,
  useParams,
} from 'react-router-dom'
import { QueryCache, QueryClient, QueryClientProvider, useQuery } from '@tanstack/react-query'
import { isAxiosError } from 'axios'
import { Profile } from '../auth/Profile'
import { authorized, type Account } from '../auth/session'
import { collect, labels, type Course, type Member } from './api'
import { Pending, TitleFields, useAction } from './shared'
import { Curriculum } from './Curriculum'
import { Invitations, Students, Transfers } from './People'
import './campus.css'

const Bank = lazy(() => import('./Bank'))

type Props = { user: Account; leave: () => void }

export function Campus({ user, leave }: Props) {
  const [client] = useState(
    () =>
      new QueryClient({
        queryCache: new QueryCache({
          onError: (error) => {
            if (isAxiosError(error) && error.response?.status === 401) leave()
          },
        }),
        defaultOptions: { queries: { retry: false } },
      }),
  )
  const home = '/' + user.role + '/courses'
  return (
    <QueryClientProvider client={client}>
      <BrowserRouter>
        <Shell user={user} leave={leave}>
          <Routes>
            {['/', '/login', '/register', '/verify-email', '/set-password'].map((path) => (
              <Route
                key={path}
                path={path}
                element={<Navigate to={'/' + user.role + '/dashboard'} replace />}
              />
            ))}
            <Route path={'/' + user.role + '/dashboard'} element={<Dashboard user={user} />} />
            <Route
              path="/profile"
              element={
                <div className="access">
                  <Profile user={user} leave={leave} />
                </div>
              }
            />
            <Route path="/notifications" element={<Inbox />} />
            {user.role === 'admin' ? (
              <>
                <Route path={home} element={<Transfers />} />
                <Route
                  path="/admin/users"
                  element={
                    <div className="access">
                      <Profile key="manage" manage user={user} leave={leave} />
                    </div>
                  }
                />
                <Route path="/admin/teachers" element={<Staff />} />
              </>
            ) : (
              <>
                <Route path={home} element={<Catalog user={user} />} />
                {['/:id', '/:id/:tab', '/:id/:tab/:target'].map((suffix) => (
                  <Route key={suffix} path={home + suffix} element={<Details user={user} home={home} />} />
                ))}
              </>
            )}
            {user.role === 'student' && (
              <>
                <Route path="/student/analytics" element={<Overview />} />
                <Route path="/student/tests/:attemptId" element={<AttemptRoute />} />
              </>
            )}
            <Route path="*" element={<Missing user={user} />} />
          </Routes>
        </Shell>
      </BrowserRouter>
    </QueryClientProvider>
  )
}

function AttemptRoute() {
  const { attemptId } = useParams()
  return attemptId && validId(attemptId) ? <TestPage key={attemptId} /> : <Missing />
}

function Settings({ course, done }: { course?: Course; done: (saved: Course) => void }) {
  const { busy, run, error } = useAction()
  return (
    <form
      className="sheet"
      onSubmit={(e) => {
        e.preventDefault()
        const data = Object.fromEntries(new FormData(e.currentTarget))
        void run(async () =>
          done(
            await authorized<Course>(
              course ? '/courses/' + course.id : '/courses',
              course ? 'patch' : 'post',
              data,
            ),
          ),
        )
      }}
    >
      <TitleFields value={course} />
      <div className="pair">
        <label>
          Освоение темы, %
          <input
            type="number"
            step=".01"
            min={50}
            max={100}
            name="mastery_threshold"
            defaultValue={course?.mastery_threshold ?? 80}
            required
          />
        </label>
        <label>
          Экзамен, %
          <input
            type="number"
            step=".01"
            min={0}
            max={100}
            name="exam_threshold"
            defaultValue={course?.exam_threshold ?? 70}
            required
          />
        </label>
      </div>
      {error}
      <button className="solid" disabled={busy}>
        {course ? 'Сохранить' : 'Создать черновик'}
      </button>
    </form>
  )
}

function Catalog({ user }: Pick<Props, 'user'>) {
  const navigate = useNavigate()
  const [creating, setCreating] = useState(false)
  const teacher = user.role === 'teacher'
  const courses = useQuery({ queryKey: ['catalog'], queryFn: () => collect<Course>('/courses') })
  const access = useQuery({
    queryKey: ['memberships'],
    queryFn: () => collect<Member>('/enrollments'),
    enabled: !teacher,
  })
  const { run, busy, error } = useAction()
  return (
    <>
      <header className="heading">
        <h1>Мои дисциплины</h1>
        {teacher && (
          <button className="solid" onClick={() => setCreating(!creating)}>
            {creating ? 'Отмена' : '+ Создать дисциплину'}
          </button>
        )}
      </header>
      {teacher ? (
        creating && <Settings done={(course) => navigate('/teacher/courses/' + course.id + '/curriculum')} />
      ) : (
        <form
          className="sheet join"
          onSubmit={(e) => {
            e.preventDefault()
            const form = e.currentTarget
            const code = new FormData(form).get('code')
            void run(async () => {
              const result = await authorized<{ course_id: string }>('/enrollments/join', 'post', { code })
              navigate('/student/courses/' + result.course_id)
            })
          }}
        >
          <label>
            Код от преподавателя
            <input name="code" autoComplete="off" maxLength={128} required />
          </label>
          <button className="solid" disabled={busy}>
            Подключиться
          </button>
        </form>
      )}
      {error}
      {courses.isError || !courses.data ? (
        <Pending query={courses} />
      ) : (
        <div className="catalog">
          {courses.data.map((course) => (
            <Link className="sheet course" key={course.id} to={course.id + (teacher ? '/curriculum' : '')}>
              <span className={'chip ' + course.status}>{labels[course.status]}</span>
              <h2>{course.title}</h2>
              <p>{course.description}</p>
              <strong>Открыть →</strong>
            </Link>
          ))}
          {!courses.data.length && !creating && (
            <p className="quiet">
              {teacher
                ? 'Создайте первую дисциплину, чтобы составить программу.'
                : 'Сейчас нет доступных дисциплин.'}
            </p>
          )}
        </div>
      )}
      {!teacher &&
        (access.data ? (
          access.data.length > 0 && (
            <section className="sheet">
              <h2>Подключения</h2>
              {access.data.map((item) => (
                <div key={item.id} className="line">
                  <div>
                    <b>{item.course_title}</b>
                    <small>{labels[item.course_status]}</small>
                  </div>
                  {item.course_status === 'archived' ? null : item.status === 'active' ? (
                    <button
                      disabled={busy}
                      onClick={() => {
                        if (confirm('Выйти из дисциплины? Для возвращения понадобится действующий код.'))
                          void run(() => authorized('/enrollments/' + item.id, 'delete'))
                      }}
                    >
                      Покинуть
                    </button>
                  ) : (
                    <small>
                      {item.self_left || item.rejoin_allowed_at
                        ? item.course_status === 'active'
                          ? 'Можно вернуться по коду'
                          : 'Возврат после возобновления'
                        : 'Доступ отозван'}
                    </small>
                  )}
                </div>
              ))}
            </section>
          )
        ) : (
          <Pending query={access} />
        ))}
    </>
  )
}

function Details({ user, home }: { user: Account; home: string }) {
  const teacher = user.role === 'teacher'
  const { id = '', tab = teacher ? 'curriculum' : 'overview', target } = useParams()
  if (!validId(id) || (target && !validId(target))) return <Missing />
  if (target && !(teacher ? ['students', 'analytics'].includes(tab) : tab === 'topics')) return <Missing />
  if (!Object.hasOwn(teacher ? teacherTabs : studentTabs, tab)) {
    if (teacher && tab === 'questions') return <Navigate replace to={home + '/' + id + '/bank'} />
    if (!teacher && tab === 'curriculum') return <Navigate replace to={home + '/' + id + '/trajectory'} />
    if (teacher || tab !== 'topics' || !target) return <Missing />
  }
  return <CoursePage key={id} id={id} tab={tab} target={target} user={user} home={home} />
}

function CoursePage({
  id,
  tab,
  target,
  user,
  home,
}: {
  id: string
  tab: string
  target?: string
  user: Account
  home: string
}) {
  const teacher = user.role === 'teacher'
  const base = home + '/' + id
  const navigate = useNavigate()
  const path = '/courses/' + id
  const course = useQuery({ queryKey: ['course', id], queryFn: () => authorized<Course>(path) })
  if (course.isError || !course.data) return <Pending query={course} />
  const row = course.data
  const writable = teacher && row.status !== 'archived'
  return (
    <div key={id}>
      <Link to={home}>← Все дисциплины</Link>
      <header className="heading">
        <h1>{row.title}</h1>
        <span className={'chip ' + row.status}>{labels[row.status]}</span>
      </header>
      {row.description && <p className="intro">{row.description}</p>}
      <nav className="tabs" aria-label="Дисциплина">
        {Object.entries(teacher ? teacherTabs : studentTabs).map(([key, title]) =>
          key === 'settings' && !writable ? null : (
            <NavLink key={key} end={key === 'overview'} to={base + (key === 'overview' ? '' : '/' + key)}>
              {title}
            </NavLink>
          ),
        )}
      </nav>
      {!teacher ? (
        tab === 'analytics' ? (
          <StudentReport own course={id} student={user.id} close={() => navigate('/student/analytics')} />
        ) : tab === 'history' ? (
          <History course={id} />
        ) : (
          <Trajectory key={tab + target} path={path} topic={target} overview={tab === 'overview'} />
        )
      ) : tab === 'settings' && !writable ? (
        <Missing />
      ) : tab === 'students' && target ? (
        <Trajectory key={target} path={path} student={target} />
      ) : tab === 'analytics' && target ? (
        <StudentReport course={id} student={target} close={() => navigate(base + '/analytics')} />
      ) : tab === 'analytics' ? (
        <CourseReport course={row.id} />
      ) : tab === 'bank' && teacher ? (
        <Suspense fallback={<p role="status">Загружаем банк…</p>}>
          <Bank path={path} editable={writable && row.status !== 'active'} />
        </Suspense>
      ) : tab === 'settings' && writable ? (
        <Lifecycle course={row} />
      ) : tab === 'reviews' && teacher ? (
        <Reviews path={path} active={row.status === 'active'} />
      ) : tab === 'students' && teacher ? (
        <Students path={path} writable={writable} active={row.status === 'active'} />
      ) : tab === 'codes' && teacher ? (
        <Invitations path={path} active={row.status === 'active'} />
      ) : (
        <Curriculum teacher={teacher} path={path} editable={writable && row.status !== 'active'} />
      )}
    </div>
  )
}

function Lifecycle({ course }: { course: Course }) {
  const { run, error, busy } = useAction()
  const [saved, setSaved] = useState(false)
  const path = '/courses/' + course.id
  const active = course.status === 'active'
  return (
    <>
      <Settings course={course} done={() => setSaved(true)} />
      {saved && <p role="status">Настройки сохранены</p>}
      <section className="sheet">
        <h2>Статус дисциплины</h2>
        <p>
          {active
            ? 'Для изменения программы приостановите обучение.'
            : 'Для активации нужны обязательная тема, настроенные тесты и банк вопросов.'}
        </p>
        {error}
        <div className="actions">
          <button
            className="solid"
            disabled={busy}
            onClick={() =>
              run(() => authorized(path + '/status', 'patch', { status: active ? 'suspended' : 'active' }))
            }
          >
            {active ? 'Приостановить' : course.status === 'draft' ? 'Активировать' : 'Возобновить'}
          </button>
          <button
            className="danger"
            disabled={busy}
            onClick={() => {
              if (confirm('Архивировать дисциплину? Восстановить её для обучения будет нельзя.'))
                void run(() => authorized(path + '/archive', 'post'))
            }}
          >
            В архив
          </button>
        </div>
      </section>
    </>
  )
}
