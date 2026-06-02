import { useState, useEffect } from "react";

export function useHealth() {
  const [health, setHealth] = useState(null);

  useEffect(() => {
    const fetch_ = () =>
      fetch("/api/health")
        .then((r) => r.json())
        .then(setHealth)
        .catch(() => setHealth({ status: "error" }));

    fetch_();
    const id = setInterval(fetch_, 10_000);
    return () => clearInterval(id);
  }, []);

  return health;
}
