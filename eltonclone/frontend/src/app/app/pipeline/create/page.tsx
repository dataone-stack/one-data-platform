'use client';

import { useSearchParams } from 'next/navigation';
import { Suspense } from 'react';
import PipelineForm from '@/components/pipeline/PipelineForm';

function Create() {
  const dup = useSearchParams().get('duplicate');
  return dup ? <PipelineForm mode="duplicate" id={Number(dup)} /> : <PipelineForm mode="create" />;
}

export default function Page() {
  return <Suspense><Create /></Suspense>;
}
