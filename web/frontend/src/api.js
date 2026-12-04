import axios from 'axios'

const api = axios.create({ baseURL: '/api', withCredentials: true })

api.interceptors.response.use(
  (r) => r,
  (err) => {
    if (err.response && err.response.status === 401 && location.pathname !== '/login') {
      location.href = '/login'
    }
    return Promise.reject(err)
  },
)

export default api
