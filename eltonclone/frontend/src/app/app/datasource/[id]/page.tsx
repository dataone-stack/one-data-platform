import { Suspense } from 'react';
import DatasourceDetail from '@/components/datasource/DatasourceDetail';

export default function Page({ params }: { params: { id: string } }) {
  return <Suspense><DatasourceDetail id={Number(params.id)} isDestination={false} /></Suspense>;
}
