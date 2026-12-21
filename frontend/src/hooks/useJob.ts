import { useEffect, useState } from 'react';
import { api, errorText } from '../api/client';
import type { Job } from '../api/types';
import { JobState } from '../api/types';
/** jobId işini etkin olduğu sürece izler; temizlemede bekleyen timer ve eski yanıtlar durdurulur. */
export function useJob(jobId: string | null) {
  const [job, setJob] = useState<Job | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    if (!jobId)
      return;
    let stopped = false;
    let timer: ReturnType<typeof setTimeout>;
    setJob(null);
    setError(null);
    const poll = async () => {
      try {
        const value = await api<Job>(`/jobs/${jobId}`);
        if (stopped)
          return;
        setJob(value);
        // Etkin işler saniyede bir yoklanır; tamamlanan iş için yeni istek açılmaz.
        if (value.status === JobState.Queued || value.status === JobState.Running)
          timer = setTimeout(poll, 1000);
      }
      catch (err) {
        if (!stopped)
          setError(errorText(err));
      }
    };
    void poll();
    return () => { stopped = true; clearTimeout(timer); };
  }, [jobId]);
  return { job: jobId ? job : null, error: jobId ? error : null };
}
