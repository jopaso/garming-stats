import { BrowserRouter, Route, Routes } from 'react-router-dom'
import Shell from './components/Shell.tsx'
import Actividades from './pages/Actividades.tsx'
import Ajustes from './pages/Ajustes.tsx'
import Analisis from './pages/Analisis.tsx'
import Camino from './pages/Camino.tsx'
import Detalle from './pages/Detalle.tsx'
import Hoy from './pages/Hoy.tsx'
import Mas from './pages/Mas.tsx'
import Nutricion from './pages/Nutricion.tsx'
import Rendimiento from './pages/Rendimiento.tsx'
import Salud from './pages/Salud.tsx'

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<Shell />}>
          <Route index element={<Hoy />} />
          <Route path="entrenos" element={<Actividades />} />
          <Route path="entrenos/:id" element={<Detalle />} />
          <Route path="salud" element={<Salud />} />
          <Route path="nutricion" element={<Nutricion />} />
          <Route path="mas" element={<Mas />} />
          <Route path="rendimiento" element={<Rendimiento />} />
          <Route path="camino" element={<Camino />} />
          <Route path="analisis" element={<Analisis />} />
          <Route path="ajustes" element={<Ajustes />} />
        </Route>
      </Routes>
    </BrowserRouter>
  )
}
