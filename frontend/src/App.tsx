import { Route, Routes } from "react-router-dom";
import ControlRoom from "./pages/ControlRoom";
import Dashboard from "./pages/Dashboard";
import Mobile from "./pages/Mobile";

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<ControlRoom />} />
      <Route path="/tableau" element={<Dashboard />} />
      <Route path="/m/:id" element={<Mobile />} />
      <Route path="*" element={<ControlRoom />} />
    </Routes>
  );
}
