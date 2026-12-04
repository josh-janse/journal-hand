import { lazy, Suspense, useEffect, useState } from "react";
import Writer from "./Writer";

const Letters = lazy(() => import("./Letters"));

function useHash() {
  const [hash, setHash] = useState(() => window.location.hash);
  useEffect(() => {
    const on = () => setHash(window.location.hash);
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  return hash;
}

export default function App() {
  const hash = useHash();
  if (hash.startsWith("#/letters")) {
    return (
      <Suspense fallback={<div className="loading">Loading letters</div>}>
        <Letters />
      </Suspense>
    );
  }
  return <Writer />;
}
