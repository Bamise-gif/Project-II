import { useState } from "react"
import { Bell, CheckCheck, Moon, Sun, X } from "lucide-react"

/*Updated to include hamburger toggle button for mobile
Pass onMenuOpen from App.jsx*/

function Header({ currentScreen, currentUser, onMenuOpen, theme, onThemeToggle, notifications = [], realRole, viewAs, onViewAs }) {
  const [isNotificationsOpen, setIsNotificationsOpen] = useState(false)
  const [readByUser, setReadByUser] = useState(() => {
    try { return JSON.parse(window.localStorage.getItem("aaua-notifications") || "{}") } catch { return {} }
  })

  const readKey = currentUser?.username || currentUser?.role || "guest"
  const readIds = readByUser[readKey] || []
  const visibleNotifications = notifications.filter((item) => item.audience.includes(currentUser?.role))
  const unreadCount = visibleNotifications.filter((item) => !readIds.includes(item.id)).length

  function markAllRead() {
    const updated = {
      ...readByUser,
      [readKey]: [...new Set([...readIds, ...visibleNotifications.map((item) => item.id)])]
    }
    setReadByUser(updated)
    window.localStorage.setItem("aaua-notifications", JSON.stringify(updated))
  }

  const SCREEN_TITLES = {
    dashboard:   "Dashboard",
    equipment:   "Equipment",
    monitoring:  "Live Monitoring",
    predictions: "Predictions",
    alerts:      "Alerts",
    maintenance: "Maintenance",
    reports:     "Reports",
    settings:    "Settings",
    generator:   "Generator GEN-001",
    asset:       "Equipment detail",
    users:       "Users",
    workorders:  "Work orders",
    twin:        "Digital twin",
    helpdesk:    currentUser?.role === "student" ? "Help desk" : "Messages",
  }

  return (
    <header className="topbar">

      {/* Hamburger — visible on mobile only */}
     
      <button
        className="hamburger-btn"
        onClick={onMenuOpen}
        aria-label="Open menu"
        aria-expanded="false"
      >
        <span className="hamburger-line" />
        <span className="hamburger-line" />
        <span className="hamburger-line" />
      </button>

      <div className="topbar-title">
        {SCREEN_TITLES[currentScreen] || "Dashboard"}
      </div>

      <div className="topbar-actions">
        <div className="notification-anchor">
        <button className="icon-btn" aria-label={`Open notifications${unreadCount ? `, ${unreadCount} unread` : ""}`} aria-expanded={isNotificationsOpen} onClick={() => setIsNotificationsOpen((open) => !open)}>
          <Bell size={18} />
          {unreadCount > 0 && <span className="notification-count">{unreadCount > 9 ? "9+" : unreadCount}</span>}
        </button>
        {isNotificationsOpen && <section className="notification-panel" aria-label="Notifications">
          <div className="notification-panel-head">
            <div><strong>Notifications</strong><span>{currentUser?.role === "student" ? "Campus updates" : "Equipment and work updates"}</span></div>
            <div className="notification-panel-actions">
              {unreadCount > 0 && <button className="notification-mark-read" onClick={markAllRead} aria-label="Mark all as read" title="Mark all as read"><CheckCheck size={16} /></button>}
              <button className="notification-close" onClick={() => setIsNotificationsOpen(false)} aria-label="Close notifications"><X size={16} /></button>
            </div>
          </div>
          {visibleNotifications.length ? <div className="notification-list">
            {visibleNotifications.map((item) => <article className={`notification-item ${readIds.includes(item.id) ? "is-read" : "is-unread"}`} key={item.id}>
              <span className={`notification-signal notification-signal-${item.kind}`} />
              <div><strong>{item.title}</strong><p>{item.message}</p><time>{item.time ? new Date(item.time).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }) : "Just now"}</time></div>
            </article>)}
          </div> : <div className="notification-empty"><span className="notification-empty-icon"><Bell size={19} /></span><strong>You’re all caught up</strong><p>New updates will appear here for your role.</p></div>}
        </section>}
        </div>
        {realRole === "admin" && onViewAs && (
          <label className="view-as" title="Preview another role's screens with this admin login">
            <span>View as</span>
            <select value={viewAs} onChange={(e) => onViewAs(e.target.value)}>
              <option value="admin">Admin</option>
              <option value="technician">Technician</option>
              <option value="student">Student</option>
            </select>
          </label>
        )}
        <button className="icon-btn" aria-label="Toggle theme" onClick={onThemeToggle}>
          {theme === "dark" ? <Sun size={18} /> : <Moon size={18} />}
        </button>
        <div className="avatar-chip">
          <div className="avatar-circle">{(currentUser?.full_name || currentUser?.username || "?").trim().charAt(0).toUpperCase()}</div>
          <span className="avatar-name" title={currentUser?.role}>{currentUser?.full_name || currentUser?.username}</span>
        </div>
      </div>
    </header>
  )
}

export default Header


