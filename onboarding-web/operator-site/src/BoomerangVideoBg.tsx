import { useEffect, useRef, useState } from 'react'

const VIDEO_URL =
  'https://d8j0ntlcm91z4.cloudfront.net/user_38xzZboKViGWJOttwIXH07lWA1P/hf_20260715_090628_7052d8a6-a094-4341-a4a2-ad58493a67a9.mp4'
const MAX_W = 960
const FPS = 30

export default function BoomerangVideoBg() {
  const videoRef = useRef<HTMLVideoElement>(null)
  const canvasRef = useRef<HTMLCanvasElement>(null)
  const [ready, setReady] = useState(false)

  useEffect(() => {
    const video = videoRef.current!
    const canvas = canvasRef.current!
    let frames: HTMLCanvasElement[] = []
    let seen = new Set<number>()
    let capturing = false
    let cancelled = false
    let rafId = 0
    let vfcId = 0
    let timer = 0

    const capture = () => {
      if (!video.videoWidth || seen.has(video.currentTime)) return
      seen.add(video.currentTime)
      const w = Math.min(MAX_W, video.videoWidth)
      const h = Math.round((video.videoHeight * w) / video.videoWidth)
      const c = document.createElement('canvas')
      c.width = w
      c.height = h
      c.getContext('2d')!.drawImage(video, 0, 0, w, h)
      frames.push(c)
    }

    const loop = () => {
      if (!capturing || cancelled) return
      capture()
      if ('requestVideoFrameCallback' in video) {
        vfcId = (video as any).requestVideoFrameCallback(loop)
      } else {
        rafId = requestAnimationFrame(loop)
      }
    }

    const onPlay = () => {
      if (capturing) return
      capturing = true
      loop()
    }

    const onEnded = () => {
      capturing = false
      if (frames.length < 2) return
      canvas.width = frames[0].width
      canvas.height = frames[0].height
      const ctx = canvas.getContext('2d')!
      ctx.drawImage(frames[0], 0, 0)
      setReady(true)

      let idx = 0
      let dir = 1
      timer = window.setInterval(() => {
        idx += dir
        if (idx >= frames.length - 1) { idx = frames.length - 1; dir = -1 }
        else if (idx <= 0) { idx = 0; dir = 1 }
        ctx.drawImage(frames[idx], 0, 0)
      }, 1000 / FPS)
    }

    video.addEventListener('play', onPlay)
    video.addEventListener('ended', onEnded)
    video.loop = false
    video.play().catch(() => {})

    return () => {
      cancelled = true
      capturing = false
      clearInterval(timer)
      cancelAnimationFrame(rafId)
      if (vfcId && 'cancelVideoFrameCallback' in video) (video as any).cancelVideoFrameCallback(vfcId)
      video.removeEventListener('play', onPlay)
      video.removeEventListener('ended', onEnded)
      frames = []
      seen = new Set()
    }
  }, [])

  return (
    <div className="absolute inset-0 z-0">
      <div className="w-full h-full scale-[1.15] origin-top overflow-hidden">
        <video
          ref={videoRef}
          src={VIDEO_URL}
          muted
          playsInline
          preload="auto"
          crossOrigin="anonymous"
          className="w-full h-full object-cover object-top"
          style={{ display: ready ? 'none' : 'block' }}
        />
        <canvas
          ref={canvasRef}
          className="w-full h-full object-cover object-top"
          style={{ display: ready ? 'block' : 'none' }}
        />
      </div>
    </div>
  )
}
