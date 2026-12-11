import { Suspense } from 'react';
import PipelineDetail from '@/components/pipeline/PipelineDetail';

export default function Page({ params }: { params: { id: string } }) {
  return <Suspense><PipelineDetail id={Number(params.id)} /></Suspense>;
}
