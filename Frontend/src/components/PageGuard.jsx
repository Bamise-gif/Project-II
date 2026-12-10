import { Component } from "react"

// Safety net around the page area: if one view throws (for example on a half-arrived reply while a
// service restarts), show a short notice and retry instead of blanking the whole app. The sidebar and
// header keep working. Each new section gets a fresh guard (key = section in App.jsx).
class PageGuard extends Component {
  constructor(props) {
    super(props)
    this.state = { error: null, tries: 0 }
  }

  static getDerivedStateFromError(error) {
    return { error }
  }

  componentDidCatch(error) {
    console.warn("View error, retrying:", error && error.message)
    clearTimeout(this.timer)
    if (this.state.tries < 5) this.timer = setTimeout(() => this.setState((s) => ({ error: null, tries: s.tries + 1 })), 2000)
  }

  componentWillUnmount() {
    clearTimeout(this.timer)
  }

  render() {
    if (!this.state.error) return this.props.children
    const gaveUp = this.state.tries >= 5
    return (
      <div className="card" style={{ borderLeft: "4px solid #D97706" }}>
        <div className="card-title">{gaveUp ? "This view could not be shown" : "Refreshing this view…"}</div>
        <p style={{ fontSize: 13, color: "#6B7280", marginTop: 6 }}>
          {gaveUp ? "Open another page from the menu and come back, or reload the browser." : "Waiting for the next reading from the model services."}
        </p>
        {gaveUp && <button className="btn btn-secondary btn-sm" style={{ marginTop: 8 }} onClick={() => this.setState({ error: null, tries: 0 })}>Try again</button>}
      </div>
    )
  }
}

export default PageGuard
