import { Suspense } from 'react';
import PipelineList from '@/components/pipeline/PipelineList';

export default function Page() {
  return <Suspense><PipelineList /></Suspense>;
}
