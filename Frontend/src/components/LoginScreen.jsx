import { useState } from "react"
import { ArrowLeft, Eye, EyeOff, GraduationCap, HardHat, ShieldCheck, CheckCircle2 } from "lucide-react"
import logo from "../assets/images/logo.png"

const API = "http://localhost:3000"

// Who can request an account, and the ID each one signs in with (PRD "Sign-up and login").
const ROLES = [
  { id: "student", label: "Student", icon: GraduationCap, idField: "matric_no", idLabel: "Matric number", idHint: "e.g. AAUA/CSC/21/0123",
    blurb: "Report a problem straight away. No waiting for approval." },
  { id: "technician", label: "Technician", icon: HardHat, idField: "staff_id", idLabel: "Staff ID from the admin", idHint: "e.g. AAUA/TECH/2026/001. Ask the facilities admin for yours",
    blurb: "Use the staff ID the facilities admin generated for you. Your account works at once." },
  { id: "admin", label: "Admin", icon: ShieldCheck, idField: "staff_id", idLabel: "Staff ID", idHint: "Your university staff number",
    blurb: "Facility managers. An existing admin must approve admin accounts." },
]

function Field({ label, hint, children }) {
  return (
    <label className="auth-field">
      <span>{label}</span>
      {children}
      {hint && <small>{hint}</small>}
    </label>
  )
}

function PasswordInput({ value, onChange, placeholder, autoComplete }) {
  const [show, setShow] = useState(false)
  return (
    <div className="auth-password">
      <input type={show ? "text" : "password"} value={value} onChange={onChange} placeholder={placeholder} autoComplete={autoComplete} required />
      <button type="button" onClick={() => setShow(!show)} aria-label={show ? "Hide password" : "Show password"}>
        {show ? <EyeOff size={16} /> : <Eye size={16} />}
      </button>
    </div>
  )
}

function LoginScreen({ onLogin, onBack, initialMode = "login" }) {
  const [mode, setMode] = useState(initialMode === "signup" ? "signup" : "login")
  const [identifier, setIdentifier] = useState("")
  const [password, setPassword] = useState("")
  const [role, setRole] = useState("student")
  const [form, setForm] = useState({ full_name: "", email: "", id: "", password: "", confirm: "" })
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)
  const [sent, setSent] = useState(null)

  const roleInfo = ROLES.find((r) => r.id === role)
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })

  function switchMode(next) {
    setMode(next)
    setError("")
    setSent(null)
  }

  function post(path, body) {
    setBusy(true)
    setError("")
    return fetch(API + path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) })
      .then((r) => r.json().then((data) => { if (!r.ok) throw new Error(data.error || "Something went wrong"); return data }))
      .catch((e) => { setError(e.message === "Failed to fetch" ? "Cannot reach the server. Is the backend running on port 3000?" : e.message); return null })
      .finally(() => setBusy(false))
  }

  function signIn(e) {
    e.preventDefault()
    if (!identifier.trim() || !password) { setError("Enter your sign-in ID and password"); return }
    post("/api/login", { username: identifier.trim(), password }).then((user) => { if (user) onLogin(user) })
  }

  function requestAccess(e) {
    e.preventDefault()
    if (form.password !== form.confirm) { setError("The two passwords do not match"); return }
    post("/api/signup", { role, full_name: form.full_name, email: form.email, password: form.password, [roleInfo.idField]: form.id })
      .then((res) => {
        if (!res) return
        if (res.token) { onLogin(res); return }   // students and technicians with a valid staff ID go straight in
        setSent({ name: form.full_name.split(" ")[0], id: form.id.toUpperCase(), role: roleInfo.label })
      })
  }

  return (
    <main className="auth-page">
      <aside className="auth-aside">
        <button className="auth-back" onClick={onBack}><ArrowLeft size={15} /> Back to AAUA Keeper</button>
        <div className="auth-brand">
          <img src={logo} alt="Adekunle Ajasin University crest" />
          <div><strong>AAUA KEEPER</strong><small>University Predictive Maintenance</small></div>
        </div>
        <div className="auth-aside-copy">
          <h1>Facilities monitoring for Adekunle Ajasin University.</h1>
          <p>Students can report a problem as soon as they sign up. Technicians join with a staff ID from the facilities admin. Sign in with your matric number, staff ID or email.</p>
        </div>
        <small className="auth-aside-foot">Predictive maintenance prototype · Department of Computer Science</small>
      </aside>

      <section className="auth-panel">
        <div className="auth-card">
          <div className="auth-tabs" role="tablist">
            <button role="tab" aria-selected={mode === "login"} className={mode === "login" ? "is-active" : ""} onClick={() => switchMode("login")}>Sign in</button>
            <button role="tab" aria-selected={mode === "signup"} className={mode === "signup" ? "is-active" : ""} onClick={() => switchMode("signup")}>Request access</button>
          </div>

          {mode === "login" && (
            <form onSubmit={signIn} className="auth-form">
              <h2>Welcome back</h2>
              <p className="auth-sub">Sign in to the AAUA Keeper workspace.</p>
              <Field label="Email, staff ID or matric number">
                <input value={identifier} onChange={(e) => setIdentifier(e.target.value)} autoComplete="username" placeholder="name@aaua.edu.ng" required />
              </Field>
              <Field label="Password">
                <PasswordInput value={password} onChange={(e) => setPassword(e.target.value)} placeholder="Your password" autoComplete="current-password" />
              </Field>
              {error && <p className="auth-error" role="alert">{error}</p>}
              <button className="auth-submit" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</button>
              <p className="auth-switch">New to AAUA Keeper? <button type="button" onClick={() => switchMode("signup")}>Request access</button></p>
            </form>
          )}

          {mode === "signup" && sent && (
            <div className="auth-form auth-sent">
              <CheckCircle2 size={34} />
              <h2>Request sent</h2>
              <p className="auth-sub">Thank you, {sent.name}. Your {sent.role.toLowerCase()} account is waiting for an administrator to approve it. Once approved, sign in with <b>{sent.id}</b> or your email.</p>
              <button className="auth-submit" onClick={() => switchMode("login")}>Back to sign in</button>
            </div>
          )}

          {mode === "signup" && !sent && (
            <form onSubmit={requestAccess} className="auth-form">
              <h2>Request access</h2>
              <p className="auth-sub">Students start at once. Technicians need the staff ID from the admin. Admin accounts are approved by an existing admin.</p>
              <div className="auth-roles" role="radiogroup" aria-label="I am a">
                {ROLES.map((r) => {
                  const Icon = r.icon
                  return (
                    <button type="button" key={r.id} role="radio" aria-checked={role === r.id}
                      className={role === r.id ? "is-active" : ""} onClick={() => { setRole(r.id); setError("") }}>
                      <Icon size={17} /> {r.label}
                    </button>
                  )
                })}
              </div>
              <p className="auth-role-blurb">{roleInfo.blurb}</p>
              <Field label="Full name">
                <input value={form.full_name} onChange={set("full_name")} autoComplete="name" placeholder="As on your university ID" required />
              </Field>
              <div className="auth-row">
                <Field label="Email">
                  <input type="email" value={form.email} onChange={set("email")} autoComplete="email" placeholder="name@aaua.edu.ng" required />
                </Field>
                <Field label={roleInfo.idLabel} hint={roleInfo.idHint}>
                  <input value={form.id} onChange={set("id")} placeholder={roleInfo.idLabel} required />
                </Field>
              </div>
              <div className="auth-row">
                <Field label="Password" hint="At least 8 characters">
                  <PasswordInput value={form.password} onChange={set("password")} placeholder="Create a password" autoComplete="new-password" />
                </Field>
                <Field label="Confirm password">
                  <PasswordInput value={form.confirm} onChange={set("confirm")} placeholder="Repeat it" autoComplete="new-password" />
                </Field>
              </div>
              {error && <p className="auth-error" role="alert">{error}</p>}
              <button className="auth-submit" disabled={busy}>{busy ? "Creating…" : role === "admin" ? "Send request" : "Create account"}</button>
              <p className="auth-switch">Already approved? <button type="button" onClick={() => switchMode("login")}>Sign in</button></p>
            </form>
          )}
        </div>
      </section>
    </main>
  )
}

export default LoginScreen
