import { useEffect, useState } from 'react'

export const ROUTES = ['home', 'how', 'intake', 'status', 'trust', 'pricing', 'about', 'login'] as const
export type Route = (typeof ROUTES)[number]

const read = (): Route => {
  const h = window.location.hash.replace('#/', '') as Route
  return ROUTES.includes(h) ? h : 'home'
}

export function useRoute(): Route {
  const [r, setR] = useState<Route>(read)
  useEffect(() => {
    const on = () => { setR(read()); window.scrollTo(0, 0) }
    window.addEventListener('hashchange', on)
    return () => window.removeEventListener('hashchange', on)
  }, [])
  return r
}
