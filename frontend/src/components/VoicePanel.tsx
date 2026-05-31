import { useEffect, useRef } from 'react'
import {
  formatDuration,
  useAudioRecorder,
} from '../hooks/useAudioRecorder'
import {
  buildAudioSource,
  useMeetingSubmit,
} from '../hooks/useMeetingSubmit'
import './VoicePanel.css'

export function VoicePanel() {
  const {
    status: recorderStatus,
    durationMs,
    error: recorderError,
    audioBlob,
    startRecording,
    stopRecording,
    resetRecording,
  } = useAudioRecorder()

  const {
    submitStatus,
    result,
    error: submitError,
    submit,
    reset: resetSubmit,
  } = useMeetingSubmit()

  const responseAudioRef = useRef<HTMLAudioElement>(null)
  const isRecording = recorderStatus === 'recording'
  const isSubmitting = submitStatus === 'submitting'
  const hasRecording = recorderStatus === 'recorded' && audioBlob !== null

  const handleReset = () => {
    resetRecording()
    resetSubmit()
  }

  const handleSubmit = () => {
    if (audioBlob) {
      void submit(audioBlob)
    }
  }

  useEffect(() => {
    if (submitStatus !== 'success' || !result) return

    const src = buildAudioSource(result)
    const audio = responseAudioRef.current
    if (!src || !audio) return

    audio.src = src
    void audio.play().catch(() => {
      /* 浏览器可能拦截自动播放，用户可手动点击播放 */
    })
  }, [submitStatus, result])

  const displayError = recorderError ?? submitError

  return (
    <section className="voice-panel">
      <p className="voice-panel__hint">
        按住下方按钮开始录音，描述<strong>你</strong>和<strong>朋友</strong>各自所在的位置，
        例如：「我在国贸，朋友在望京 SOHO」。
      </p>

      <div className="recorder">
        <div className="recorder__visual">
          <div
            className={`recorder__ring ${isRecording ? 'recorder__ring--active' : ''}`}
          />
          {isRecording ? (
            <button
              type="button"
              className="recorder__btn recorder__btn--stop"
              onClick={stopRecording}
              aria-label="停止录音"
            >
              停止
            </button>
          ) : (
            <button
              type="button"
              className="recorder__btn"
              onClick={() => void startRecording()}
              disabled={isSubmitting || recorderStatus === 'unsupported'}
              aria-label="开始录音"
            >
              {hasRecording ? '重录' : '录音'}
            </button>
          )}
        </div>

        {(isRecording || hasRecording) && (
          <>
            <div className="recorder__timer">{formatDuration(durationMs)}</div>
            <div className="recorder__timer-label">
              {isRecording ? '正在录音…' : '录音完成'}
            </div>
          </>
        )}

        {hasRecording && !isRecording && (
          <div className="recorder__actions">
            <button
              type="button"
              className="btn-secondary"
              onClick={handleReset}
              disabled={isSubmitting}
            >
              清除
            </button>
            <button
              type="button"
              className="btn-primary"
              onClick={handleSubmit}
              disabled={isSubmitting}
            >
              {isSubmitting ? '分析中…' : '提交分析'}
            </button>
          </div>
        )}
      </div>

      {recorderStatus === 'unsupported' && (
        <div className="alert alert--error">当前浏览器不支持麦克风录音</div>
      )}

      {displayError && (
        <div className="alert alert--error" role="alert">
          {displayError}
        </div>
      )}

      {isSubmitting && (
        <div className="alert alert--loading">
          正在识别语音、分析位置并生成推荐，请稍候…
        </div>
      )}

      {submitStatus === 'success' && result && (
        <div className="result">
          {result.transcript && (
            <div className="result__block">
              <p className="result__label">识别文本</p>
              <p className="result__text">{result.transcript}</p>
            </div>
          )}

          {result.reply_text && (
            <div className="result__block">
              <p className="result__label">推荐回答</p>
              <p className="result__text">{result.reply_text}</p>
            </div>
          )}

          {buildAudioSource(result) && (
            <div className="result__block">
              <p className="result__label">语音回复</p>
              <div className="audio-player">
                <span className="audio-player__badge">TTS</span>
                <audio ref={responseAudioRef} controls />
              </div>
            </div>
          )}
        </div>
      )}
    </section>
  )
}
