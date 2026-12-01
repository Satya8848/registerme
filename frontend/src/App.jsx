import { useEffect, useState } from "react";

const EMPTY = { name: "", email: "", password: "", confirm: "" };

function validate(form) {
  const errors = {};
  if (form.name.trim().length < 2) errors.name = "Enter at least 2 characters.";
  if (!/^\S+@\S+\.\S+$/.test(form.email)) errors.email = "Enter a valid email.";
  if (form.password.length < 8) errors.password = "Use at least 8 characters.";
  else if (!/\d/.test(form.password) || !/[a-z]/i.test(form.password))
    errors.password = "Use letters and numbers.";
  if (form.confirm !== form.password) errors.confirm = "Passwords do not match.";
  return errors;
}

function apiError(body) {
  if (typeof body?.detail === "string") return body.detail;
  if (Array.isArray(body?.detail)) return body.detail.map((d) => d.msg).join(", ");
  return "Something went wrong. Please try again.";
}

export default function App() {
  const [form, setForm] = useState(EMPTY);
  const [errors, setErrors] = useState({});
  const [message, setMessage] = useState(null);
  const [busy, setBusy] = useState(false);
  const [users, setUsers] = useState({ total: 0, users: [] });
  const [server, setServer] = useState(null);

  async function loadUsers() {
    try {
      const res = await fetch("/api/users");
      if (res.ok) setUsers(await res.json());
      const info = await fetch("/api/info");
      if (info.ok) setServer(await info.json());
    } catch {
      /* backend not reachable yet; the form still renders */
    }
  }

  useEffect(() => {
    loadUsers();
  }, []);

  function update(field) {
    return (e) => setForm({ ...form, [field]: e.target.value });
  }

  async function submit(e) {
    e.preventDefault();
    const found = validate(form);
    setErrors(found);
    setMessage(null);
    if (Object.keys(found).length) return;

    setBusy(true);
    try {
      const res = await fetch("/api/register", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name: form.name, email: form.email, password: form.password }),
      });
      const body = await res.json().catch(() => ({}));
      if (res.ok) {
        setMessage({ ok: true, text: `Welcome, ${body.name}! You are registered.` });
        setForm(EMPTY);
        loadUsers();
      } else {
        setMessage({ ok: false, text: apiError(body) });
      }
    } catch {
      setMessage({ ok: false, text: "Cannot reach the server." });
    } finally {
      setBusy(false);
    }
  }

  const field = (name, label, type = "text", autoComplete) => (
    <label className="field">
      <span>{label}</span>
      <input
        type={type}
        value={form[name]}
        onChange={update(name)}
        autoComplete={autoComplete}
        aria-invalid={Boolean(errors[name])}
      />
      {errors[name] && <small className="error">{errors[name]}</small>}
    </label>
  );

  return (
    <main className="page">
      <section className="card">
        <h1>Create your account</h1>
        <p className="muted">RegisterMe · a demo app for Docker, Kubernetes and CI/CD</p>
        <form onSubmit={submit} noValidate>
          {field("name", "Full name", "text", "name")}
          {field("email", "Email", "email", "email")}
          {field("password", "Password", "password", "new-password")}
          {field("confirm", "Confirm password", "password", "new-password")}
          <button type="submit" disabled={busy}>
            {busy ? "Registering…" : "Register"}
          </button>
        </form>
        {message && <p className={message.ok ? "notice ok" : "notice bad"}>{message.text}</p>}
      </section>

      <section className="card">
        <h2>
          Registered users <span className="count">{users.total}</span>
        </h2>
        {users.users.length === 0 ? (
          <p className="muted">No one has registered yet.</p>
        ) : (
          <table>
            <thead>
              <tr>
                <th>Name</th>
                <th>Email</th>
                <th>Joined</th>
              </tr>
            </thead>
            <tbody>
              {users.users.map((u) => (
                <tr key={u.id}>
                  <td>{u.name}</td>
                  <td>{u.email}</td>
                  <td>{new Date(u.created_at).toLocaleString()}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        {server && (
          <p className="muted small">
            Served by pod <code>{server.pod}</code> · version <code>{server.version}</code>
          </p>
        )}
      </section>
    </main>
  );
}
