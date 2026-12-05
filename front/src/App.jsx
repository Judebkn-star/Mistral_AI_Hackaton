import React, { useEffect, useState } from "react";
import ControlRoom from "./ControlRoom.jsx";
import Dashboard from "./Dashboard.jsx";
import Mobile from "./Mobile.jsx";
import { useRun } from "./useRun.js";

const route = () => (location.hash.replace(/^#\/?/, "").split("?")[0] || "room");

export default function App() {
  const [page, setPage] = useState(route());
  const run = useRun();
  useEffect(() => {
    const on = () => setPage(route());
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);

  if (page === "mobile") return <Mobile />;

  return (
    <>
      <header className="top">
        <h1>Sentinelle</h1>
        <nav>
          <a href="#/" className={page === "room" ? "on" : ""}>Salle de contrôle</a>
          <a href="#/dashboard" className={page === "dashboard" ? "on" : ""}>Tableau de bord</a>
        </nav>
        <span className="tagline">Timestral voit venir. Les agents débattent. L'humain décide.</span>
      </header>
      <main>{page === "dashboard" ? <Dashboard run={run} /> : <ControlRoom run={run} />}</main>
    </>
  );
}
