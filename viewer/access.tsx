import { useEffect, useState, useRef, type ReactNode } from 'react'
import {
  Activity,
  ArrowRight,
  ArrowLeft,
  Eye,
  EyeOff,
  ShieldCheck,
  Users,
  Monitor,
  LockKeyhole,
  UserRound,
  Moon,
  Sun,
  KeyRound,
  LogOut,
  RefreshCw,
  Search,
  Clock3,
  Check,
  UserRoundCheck,
  Shield,
  ArrowUpRight,
  ArrowDownRight,
} from 'lucide-react'
import { api } from './transport'

export type Identity = {
  verification?: boolean
  name: string | null
  owner: boolean
  registration: boolean
  sessions: number
}
type Action = (path: string, p?: object) => Promise<boolean>
import { ThemeButton, type Theme } from './theme'
type Series = { indexHistory: [string, number][]; trends: Record<string, number[]> }
const value = (n: number) =>
  (n / 100).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
const date = (d: string) =>
  new Date(d + 'T00:00Z').toLocaleDateString('en-GB', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
    timeZone: 'UTC',
  })
const stamp = (n: number) =>
  new Date(n * 1000).toLocaleString('en-GB', {
    day: 'numeric',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
    timeZone: 'Asia/Kolkata',
  })

export function Mark() {
  return (
    <div className="brand inline">
      <svg width="34" height="34" viewBox="0 0 32 32" aria-hidden="true">
        <rect width="32" height="32" fill="#265cf6" rx="9" />
        <path d="M6 23L11 10H15.5L10.5 23Z" fill="#bed9ff" />
        <path d="M12.5 23L19 6.5H23.5L17 23Z" fill="white" />
        <path d="M19 23L22.5 14H27L23.5 23Z" fill="#89f3e4" />
      </svg>
      <span className="word">
        Parallel<em>Trade</em>
      </span>
    </div>
  )
}
function graph(values: number[], width: number, height: number) {
  const low = Math.min(...values),
    span = Math.max(...values) - low || 1
  return values.map((v, i) => [
    (i * width) / Math.max(values.length - 1, 1),
    height - ((v - low) * height) / span,
  ])
}
export function Spark({ values }: { values: number[] }) {
  if (!values?.length) return null
  return (
    <svg className="spark" aria-hidden="true" viewBox="-2 -3 78 31">
      <polyline
        points={graph(values, 74, 25).join(' ')}
        fill="none"
        stroke="currentColor"
        strokeWidth="1.75"
        strokeLinejoin="round"
        strokeLinecap="round"
      />
    </svg>
  )
}
function MarketArt({ series }: { series: Series }) {
  const [length, range] = useState(63)
  const bars = series.indexHistory.slice(-length)
  const vals = bars.map((b) => b[1])
  const points = graph(vals, 600, 188)
  const last = vals.at(-1)!,
    delta = (last / vals[0] - 1) * 100
  const path = 'M' + points.join('L')
  return (
    <section className="market-art" aria-label="NIFTY 50 historical performance">
      <div className="art-head row">
        <span className="inline">
          <Activity /> MARKET SNAPSHOT
        </span>
        <span>{date(bars.at(-1)![0])}</span>
      </div>
      <div className="art-chart">
        <div className="row">
          <h2>NIFTY 50</h2>
          <div className="art-range">
            {[21, 63, 126, 252].map((n, i) => (
              <button
                key={n}
                title={n + ' trading sessions'}
                aria-pressed={n === length}
                onClick={() => range(n)}
              >
                {['1M', '3M', '6M', '1Y'][i]}
              </button>
            ))}
          </div>
        </div>
        <div className="art-value inline">
          {value(last)}
          <span className={delta >= 0 ? 'positive' : 'negative'}>
            {delta >= 0 ? <ArrowUpRight /> : <ArrowDownRight />}
            {Math.abs(delta).toFixed(2)}%
          </span>
        </div>
        <div className="art-plot">
          <svg
            key={length}
            viewBox="-8 -20 624 244"
            preserveAspectRatio="none"
            role="img"
            aria-label={'Closing prices over ' + bars.length + ' trading sessions'}
          >
            <defs>
              <linearGradient id="lake" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0" stopColor="#53ffdf" stopOpacity="0.36" />
                <stop offset="1" stopColor="#68aaff" stopOpacity="0" />
              </linearGradient>
            </defs>
            {Array.from({ length: 9 }, (_, i) => (
              <path key={i} d={'M' + i * 75 + ' -20V218'} stroke="#d2e6ff1c" strokeDasharray="3 5" />
            ))}
            {[0, 47, 94, 141, 188].map((n) => (
              <path key={n} d={'M0 ' + n + 'H600'} stroke="#d2e6ff21" strokeDasharray="3 5" />
            ))}
            <path d={path + ' L600 224H0Z'} fill="url(#lake)" />
            <path
              className="index-line"
              d={path}
              stroke="#81ffdf"
              strokeWidth="2.75"
              strokeLinejoin="round"
              vectorEffect="non-scaling-stroke"
              fill="none"
            />
            <circle cx="600" cy={points.at(-1)![1]} r="13" fill="#7effde44" />
            <circle
              cx="600"
              cy={points.at(-1)![1]}
              r="5.3"
              fill="#8affe0"
              stroke="white"
              strokeWidth="2"
            />
          </svg>
        </div>
        <div className="art-ticks row">
          {[0, 0.25, 0.5, 0.75, 1].map((t) => (
            <span key={t}>{date(bars[Math.round(t * (bars.length - 1))][0]).slice(0, -5)}</span>
          ))}
        </div>
      </div>
      <div className="art-list">
        <div className="row">
          <span>NSE stocks</span>
          <span>Daily change</span>
        </div>
        {['RELIANCE', 'TCS', 'INFY']
          .filter((s) => series.trends[s]?.length > 1)
          .map((s) => {
            const v = series.trends[s],
              close = v.at(-1)!,
              change = 100 * (close / v.at(-2)! - 1)
            return (
              <div className="strip" key={s}>
                <strong>{s}</strong>
                <Spark values={v} />
                <span>₹{value(close)}</span>
                <span className={change >= 0 ? 'positive' : 'negative'}>
                  {change >= 0 ? '+' : ''}
                  {change.toFixed(2)}%
                </span>
              </div>
            )
          })}
      </div>
    </section>
  )
}
function Password({
  name,
  label,
  auto = 'current-password',
}: {
  name: string
  label: string
  auto?: string
}) {
  const [visible, show] = useState(false)
  return (
    <div className="form-item">
      <label htmlFor={name}>{label}</label>
      <div className="input-wrap">
        <LockKeyhole />
        <input
          id={name}
          name={name}
          type={visible ? 'text' : 'password'}
          autoComplete={auto}
          required
          minLength={10}
          maxLength={128}
          placeholder={auto === 'new-password' ? 'At least 10 characters' : 'Enter your password'}
        />
        <button
          type="button"
          className="icon"
          aria-label={(visible ? 'Hide ' : 'Show ') + label.toLowerCase()}
          aria-pressed={visible}
          onClick={() => show(!visible)}
        >
          {visible ? <EyeOff /> : <Eye />}
        </button>
      </div>
    </div>
  )
}
export function Access({
  user,
  series,
  act,
  error,
  invite,
  back,
  clear,
  theme,
}: {
  user: Identity
  series: Series
  act: Action
  error: string
  invite: string
  back: () => void
  clear: () => void
  theme: Theme
}) {
  const [create, setCreate] = useState(!!invite),
    [busy, setBusy] = useState(false),
    [issue, warn] = useState('')
  const [reset, resetting] = useState(false)
  const [hint, inform] = useState('')
  const owner = !!invite
  const verify = user.verification && (reset || create)
  async function request(form: HTMLFormElement) {
    const f = new FormData(form)
    clear()
    warn('')
    inform('')
    setBusy(true)
    try {
      await api('send_code', {
        name: f.get('name'),
        purpose: reset ? 'recover' : 'register',
        ...(create ? { email: f.get('email') } : {}),
        ...(owner ? { invite } : {}),
      })
      inform('If eligible, you’ll receive an eight-digit code. It expires in 10 minutes.')
    } catch (e) {
      warn((e as Error).message)
    } finally {
      setBusy(false)
    }
  }
  const toggle = () => {
    clear()
    warn('')
    resetting(false)
    inform('')
    setCreate(!create)
  }
  return (
    <main className="gateway">
      <section className="portal">
        <div className="row portal-brand">
          <Mark />
          <ThemeButton {...theme} />
        </div>
        <div className="portal-form">
          {owner && (
            <span className="badge-owner inline">
              <ShieldCheck />
              Owner setup
            </span>
          )}
          <h1>
            {owner
              ? create
                ? 'Set up your admin account'
                : 'Activate admin access'
              : create
                ? 'Create your account'
                : reset
                  ? 'Reset password'
                  : 'Welcome back'}
          </h1>
          <p>
            {owner
              ? 'This one-time invitation gives you control over workspace access.'
              : create
                ? 'Keep your watchlist, backtests and paper trades together.'
                : reset
                  ? 'Request a code at your registered email address.'
                  : 'Sign in to your trading workspace.'}
          </p>
          <form
            className="access-form"
            key={String(create) + String(reset)}
            onSubmit={async (e) => {
              e.preventDefault()
              const f = new FormData(e.currentTarget)
              if (create && f.get('password') !== f.get('confirm')) {
                warn('Passwords don’t match.')
                return
              }
              warn('')
              setBusy(true)
              if (reset) {
                clear()
                try {
                  await api('recover', {
                    name: f.get('name'),
                    password: f.get('password'),
                    code: f.get('code'),
                  })
                  resetting(false)
                  inform('Password updated. Sign in with your new password.')
                } catch (e) {
                  warn((e as Error).message)
                } finally {
                  setBusy(false)
                }
                return
              }
              await act(create ? 'register' : 'login', {
                ...(verify ? { email: f.get('email'), code: f.get('code') } : {}),
                ...(f.get('otp') ? { otp: f.get('otp') } : {}),
                name: f.get('name'),
                password: f.get('password'),
                ...(owner ? { invite } : {}),
              })
              setBusy(false)
            }}
          >
            <div className="form-item">
              <label htmlFor="username">Username</label>
              <div className="input-wrap">
                <UserRound />
                <input
                  id="username"
                  name="name"
                  autoComplete="username"
                  placeholder={create ? 'Choose a username' : 'Enter your username'}
                  required
                  minLength={3}
                  maxLength={32}
                  pattern="[A-Za-z0-9_]+"
                  title="3–32 letters, digits or underscores"
                />
              </div>
            </div>
            {verify && (
              <>
                {create && (
                  <div className="form-item">
                    <label htmlFor="email">Email address</label>
                    <div className="input-wrap">
                      <UserRound />
                      <input
                        id="email"
                        name="email"
                        autoComplete="email"
                        type="email"
                        maxLength={254}
                        required
                      />
                    </div>
                  </div>
                )}
                <button
                  type="button"
                  className="outline wide"
                  disabled={busy}
                  onClick={(e) => request(e.currentTarget.form!)}
                >
                  Send verification code
                </button>
                <div className="form-item">
                  <label htmlFor="code">Email code</label>
                  <div className="input-wrap">
                    <KeyRound />
                    <input
                      id="code"
                      name="code"
                      required
                      inputMode="numeric"
                      pattern="[0-9]{8}"
                      maxLength={8}
                      autoComplete="one-time-code"
                    />
                  </div>
                </div>
              </>
            )}
            {hint && <p role="status">{hint}</p>}
            {user.verification && !reset && (!create || owner) && (
              <div className="form-item">
                <label htmlFor="otp">Authenticator code · owner only</label>
                <div className="input-wrap">
                  <ShieldCheck />
                  <input
                    id="otp"
                    name="otp"
                    required={owner}
                    inputMode="numeric"
                    pattern="[0-9]{6}"
                    maxLength={6}
                    autoComplete="off"
                  />
                </div>
              </div>
            )}
            <Password
              name="password"
              label="Password"
              auto={create || reset ? 'new-password' : 'current-password'}
            />
            {create && <Password name="confirm" label="Confirm password" auto="new-password" />}
            {(issue || error) && (
              <p className="notice" role="alert">
                {issue || error}
              </p>
            )}
            <button className="primary wide" type="submit" disabled={busy}>
              {busy
                ? 'Please wait…'
                : owner
                  ? 'Activate admin access'
                  : create
                    ? 'Create account'
                    : reset
                      ? 'Reset password'
                      : 'Sign in'}
              <ArrowRight />
            </button>
          </form>
          {user.verification && !owner && !create && (
            <p className="change-auth">
              <button
                disabled={busy}
                onClick={() => {
                  clear()
                  warn('')
                  inform('')
                  resetting(!reset)
                }}
              >
                {reset ? 'Back to sign in' : 'Forgot password?'}
              </button>
            </p>
          )}
          {owner || user.registration || create ? (
            <p className="change-auth">
              {create ? 'Already have an account?' : 'New to ParallelTrade?'}{' '}
              <button onClick={toggle} disabled={busy}>
                {create ? 'Sign in' : 'Create account'}
              </button>
            </p>
          ) : (
            <p className="change-auth">New registrations are paused.</p>
          )}
          {(!owner || !user.name) && (
            <>
              <div className="or">or</div>
              <button
                disabled={busy}
                type="button"
                className="wide outline guest"
                onClick={async () => {
                  if (user.name) return back()
                  warn('')
                  clear()
                  setBusy(true)
                  await act('guest')
                  setBusy(false)
                }}
              >
                {user.name ? 'Return to workspace' : 'Continue as guest'}
              </button>
            </>
          )}
          {owner && (
            <button className="inline return" disabled={busy} onClick={back}>
              <ArrowLeft />
              Cancel setup
            </button>
          )}
        </div>
        <small className="privacy">
          <ShieldCheck />
          Research and simulated trading only
          {user.verification && (
            <a href="/policies" target="_blank" rel="noreferrer">
              Privacy and terms
            </a>
          )}
        </small>
      </section>
      <MarketArt series={series} />
    </main>
  )
}

export function Account({
  user,
  theme,
  act,
  signout,
  report,
}: {
  user: Identity
  theme: Theme
  act: Action
  signout: () => void
  report: (s: string) => void
}) {
  const [msg, success] = useState(''),
    [busy, wait] = useState(false)
  const perform = async (action: string, p: object, done: string) => {
    wait(true)
    success('')
    const ok = await act(action, p)
    if (ok) success(done)
    wait(false)
    return ok
  }
  return (
    <div className="account-grid">
      <div className="stack-cards">
        <section className="card">
          <div className="inline user-title">
            <span className="avatar">{user.name?.[0]}</span>
            <div>
              <h2>{user.name}</h2>
              <p>{user.owner ? 'Workspace owner' : 'Member'}</p>
            </div>
          </div>
          <div className="row pref">
            <span className="inline">
              <Monitor />
              {user.sessions} active session{user.sessions === 1 ? '' : 's'}
            </span>
            <button
              className="outline"
              disabled={busy || user.sessions < 2}
              onClick={() => perform('signout_others', {}, 'Signed out all other sessions.')}
            >
              Sign out others
            </button>
          </div>
          <button className="outline wide" onClick={signout} disabled={busy}>
            <LogOut />
            Sign out
          </button>
        </section>
        <section className="card">
          <h2>
            <Sun />
            Appearance
          </h2>
          <p>Remember this theme on this device.</p>
          <div className="seg modes">
            {['Light', 'Dark'].map((label, i) => (
              <button
                key={label}
                aria-pressed={theme.dark === Boolean(i)}
                onClick={() => {
                  if (theme.dark !== Boolean(i)) theme.toggle()
                }}
              >
                {i ? <Moon /> : <Sun />}
                {label}
              </button>
            ))}
          </div>
        </section>
      </div>
      <section className="card">
        <h2>
          <KeyRound />
          Change password
        </h2>
        <p>Changing your password signs you out on all other devices.</p>
        <form
          className="access-form"
          onSubmit={async (e) => {
            e.preventDefault()
            const form = e.currentTarget,
              f = new FormData(form)
            success('')
            if (f.get('password') !== f.get('confirm')) return report('Passwords don’t match.')
            if (
              await perform(
                'password',
                { current: f.get('current'), password: f.get('password') },
                'Password changed.',
              )
            )
              form.reset()
          }}
        >
          <Password name="current" label="Current password" />
          <Password name="password" label="New password" auto="new-password" />
          <Password name="confirm" label="Confirm password" auto="new-password" />
          <button className="primary" disabled={busy}>
            Update password
          </button>
        </form>
      </section>
      {msg && (
        <div className="success inline" role="status">
          <Check />
          {msg}
        </div>
      )}
    </div>
  )
}

type Member = {
  name: string
  disabled: boolean
  owner: boolean
  sessions: number
  lastLogin: number | null
}
type Overview = {
  registration: boolean
  users: Member[]
  events: { actor: string; target: string; event: string; stamp: number }[]
}
type Change = { action: string; label: string; description: string; params: object }
export function Admin({ refreshIdentity }: { refreshIdentity: () => void }) {
  const [info, update] = useState<Overview>(),
    [query, search] = useState(''),
    [error, report] = useState(''),
    [busy, wait] = useState(false)
  const [pending, confirm] = useState<Change>()
  const dialog = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    if (pending) dialog.current?.showModal()
  }, [pending])
  async function load(action = 'admin', params = {}) {
    report('')
    wait(true)
    try {
      update(await api<Overview>(action, params))
      if (action !== 'admin') refreshIdentity()
    } catch (e) {
      report((e as Error).message)
      refreshIdentity()
    } finally {
      wait(false)
      confirm(undefined)
    }
  }
  useEffect(() => {
    load()
  }, [])
  if (!info)
    return (
      <div className="card">
        {error || 'Loading members…'}
        {error && <button onClick={() => load()}>Retry</button>}
      </div>
    )
  const rows = info.users.filter((u) => u.name.includes(query.toLowerCase().trim()))
  const n = info.users.filter((u) => u.disabled).length
  const change = (u: Member, act: string, label: string, description: string) => (
    <button
      className="outline"
      key={act}
      disabled={busy}
      onClick={() =>
        confirm({ action: act, label: label + ' ' + u.name, description, params: { target: u.name } })
      }
    >
      {label}
    </button>
  )
  return (
    <div className="admin-area">
      {error && (
        <p className="notice" role="alert">
          {error}
        </p>
      )}
      <div className="stats">
        {(
          [
            ['Members', info.users.length, <Users />],
            ['Enabled', info.users.length - n, <UserRoundCheck />],
            ['Signed-in sessions', info.users.reduce((a, b) => a + b.sessions, 0), <Monitor />],
            ['Suspended', n, <Shield />],
          ] as [string, number, ReactNode][]
        ).map(([label, v, icon]) => (
          <div key={label} className="card stat">
            <div className="row">
              {label}
              {icon}
            </div>
            <strong>{v}</strong>
          </div>
        ))}
      </div>
      <section className="card row wrap policy">
        <div>
          <h2>New registrations</h2>
          <p>Guests can still explore the market. Existing members can sign in.</p>
        </div>
        <button
          role="switch"
          aria-checked={info.registration}
          aria-label="Allow new registrations"
          disabled={busy}
          onClick={() =>
            confirm({
              action: 'registration',
              label: info.registration ? 'Pause registrations' : 'Open registrations',
              description: info.registration
                ? 'New accounts cannot be created until you reopen registration.'
                : 'Visitors will be able to create accounts.',
              params: { enabled: !info.registration },
            })
          }
        >
          {info.registration ? 'Open' : 'Paused'}
          <span />
        </button>
      </section>
      <section className="card universe">
        <div className="row wrap toolbar">
          <h2>
            <Users />
            Members
          </h2>
          <div className="inline">
            <label className="search">
              <Search />
              <input
                type="search"
                aria-label="Search members"
                placeholder="Search members"
                value={query}
                onChange={(e) => search(e.target.value)}
              />
            </label>
            <button
              className="outline"
              aria-label="Refresh members"
              disabled={busy}
              onClick={() => load()}
            >
              <RefreshCw />
            </button>
          </div>
        </div>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                {['Username', 'Role', 'Status', 'Last sign-in (IST)', 'Sessions', 'Access'].map((s) => (
                  <th key={s}>{s}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((u) => (
                <tr key={u.name}>
                  <td>
                    <b>{u.name}</b>
                  </td>
                  <td>{u.owner ? 'Owner' : 'Member'}</td>
                  <td>
                    <span className={u.disabled ? 'down' : 'up'}>
                      {u.disabled ? 'Suspended' : 'Enabled'}
                    </span>
                  </td>
                  <td>{u.lastLogin ? stamp(u.lastLogin) : '—'}</td>
                  <td>{u.sessions}</td>
                  <td>
                    <div className="inline">
                      {u.owner ? (
                        'Your account'
                      ) : u.disabled ? (
                        change(u, 'restore', 'Restore', 'Allow this member to sign in again.')
                      ) : (
                        <>
                          {!!u.sessions &&
                            change(u, 'revoke', 'Sign out', 'End all active sessions for this member.')}
                          {change(
                            u,
                            'suspend',
                            'Suspend',
                            'Sign this member out and block sign-in until restored. Saved data stays intact.',
                          )}
                        </>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {!rows.length && <p className="empty">No matching members.</p>}
      </section>
      <section className="card audit">
        <h2>
          <Clock3 />
          Recent activity
        </h2>
        {info.events.map((ev, i) => (
          <div key={i} className="row">
            <div>
              <b>{ev.actor}</b> · {ev.event} {ev.target}
            </div>
            <small>{stamp(ev.stamp)} IST</small>
          </div>
        ))}
      </section>
      {pending && (
        <dialog ref={dialog} onCancel={() => confirm(undefined)}>
          <h2>{pending.label}?</h2>
          <p>{pending.description}</p>
          <div className="inline">
            <button className="outline" disabled={busy} onClick={() => confirm(undefined)}>
              Cancel
            </button>
            <button
              className="primary"
              disabled={busy}
              onClick={() => load(pending.action, pending.params)}
            >
              Confirm
            </button>
          </div>
        </dialog>
      )}
    </div>
  )
}
