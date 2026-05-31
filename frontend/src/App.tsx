import { VoicePanel } from './components/VoicePanel'
import './App.css'

function App() {
  return (
    <div className="app">
      <header className="app__header">
        <span className="app__badge">Audio Helper</span>
        <h1 className="app__title">相遇地点助手</h1>
        <p className="app__subtitle">
          用语音告诉我和朋友的位置，系统将为你推荐合适的见面地点，并用语音读出结果。
        </p>
      </header>

      <main className="app__main">
        <VoicePanel />
      </main>

      <footer className="app__footer">
        后端接口 <code>localhost:8007</code> · 开发端口 <code>5175</code>
      </footer>
    </div>
  )
}

export default App
