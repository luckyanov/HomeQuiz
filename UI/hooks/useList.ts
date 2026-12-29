import { useEffect, useState } from "react";

export function useList<T>(fetchList: () => Promise<T[]>) {
  const [items, setItems] = useState<T[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);
  const [revision, setRevision] = useState(0);

  useEffect(() => {
    let current = true;
    setLoading(true);
    setError(false);
    fetchList()
      .then(data => { if (current) setItems(data); })
      .catch(() => { if (current) setError(true); })
      .finally(() => { if (current) setLoading(false); });
    return () => { current = false; };
  }, [fetchList, revision]);

  return { items, setItems, loading, error, reload: () => setRevision(n => n + 1) };
}
