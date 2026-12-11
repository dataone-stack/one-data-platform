'use client';

import { useSearchParams } from 'next/navigation';
import { Suspense } from 'react';
import DatasourceForm from '@/components/datasource/DatasourceForm';

function Create() {
  const typeId = Number(useSearchParams().get('sourceTypeId'));
  return <DatasourceForm isDestination={false} typeId={typeId} />;
}

export default function Page() {
  return <Suspense><Create /></Suspense>;
}
