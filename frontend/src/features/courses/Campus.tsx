import { CourseReport, Inbox, InboxLink, Overview } from './Reports'
import Trajectory from './Trajectory'
import { TestPage } from './Tests'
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
import { authorized, publicPost, type Account } from '../auth/session'
import { collect, labels, type Course, type Member } from './api'
import { Pending, TitleFields, useAction } from './shared'
import { Curriculum } from './Curriculum'
import { Invitations, Students, Transfers } from './People'
import './campus.css'

const Bank = lazy(() => import('./Bank'))

type Props = { user: Account; leave: () => void }
const names = { teacher: 'Преподаватель', student: 'Студент', admin: 'Администратор' }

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
        <div className="campus">
          <aside className="rail">
            <Link to={home} className="wordmark">
              <span>AL</span>AdaptiveLearn
            </Link>
            <nav>
              <NavLink to={home}>Дисциплины</NavLink>
              {user.role === 'student' && <NavLink to="/student/analytics">Аналитика</NavLink>}
              <InboxLink />
              <NavLink to="/profile">Профиль</NavLink>
            </nav>
            <div className="who">
              <b>
                {user.first_name} {user.last_name}
              </b>
              <small>{names[user.role]}</small>
            </div>
            <Exit leave={leave} />
          </aside>
          <main className="workspace">
            <Routes>
              <Route path="/notifications" element={<Inbox />} />
              {user.role === 'student' && (
                <Route path="/student/analytics" element={<Overview student={user.id} />} />
              )}
              {user.role === 'student' && <Route path="/student/tests/:attemptId" element={<TestPage />} />}
              <Route
                path="/profile"
                element={
                  <div className="access">
                    <Profile user={user} leave={leave} />
                  </div>
                }
              />
              <Route path={home} element={user.role === 'admin' ? <Transfers /> : <Catalog user={user} />} />
              {user.role !== 'admin' && (
                <Route
                  path={home + '/:id/:tab'}
                  element={<Details teacher={user.role === 'teacher'} home={home} />}
                />
              )}
              <Route path="*" element={<Navigate to={home} replace />} />
            </Routes>
          </main>
        </div>
      </BrowserRouter>
    </QueryClientProvider>
  )
}

function Exit({ leave }: Pick<Props, 'leave'>) {
  const { busy, error, run } = useAction()
  return (
    <div>
      {error}
      <button
        className="exit"
        disabled={busy}
        onClick={() =>
          run(async () => {
            await publicPost('/auth/logout')
            leave()
          })
        }
      >
        Выйти
      </button>
    </div>
  )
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
              navigate('/student/courses/' + result.course_id + '/curriculum')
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
            <Link className="sheet course" key={course.id} to={course.id + '/curriculum'}>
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

function Details({ teacher, home }: { teacher: boolean; home: string }) {
  const { id, tab } = useParams()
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
      {teacher && (
        <nav className="tabs">
          <NavLink to={home + '/' + id + '/curriculum'}>Программа</NavLink>
          <NavLink to={home + '/' + id + '/bank'}>Банк и тесты</NavLink>
          <NavLink to={home + '/' + id + '/students'}>Студенты</NavLink>
          <NavLink to={home + '/' + id + '/codes'}>Коды</NavLink>
          <NavLink to={home + '/' + id + '/reviews'}>Работы</NavLink>
          <NavLink to={home + '/' + id + '/analytics'}>Аналитика</NavLink>
          {writable && <NavLink to={home + '/' + id + '/settings'}>Настройки</NavLink>}
        </nav>
      )}
      {!teacher ? (
        <Trajectory path={path} />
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
