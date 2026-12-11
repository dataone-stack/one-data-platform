import DatasourceForm from '@/components/datasource/DatasourceForm';

export default function Page({ params }: { params: { id: string } }) {
  return <DatasourceForm isDestination={false} id={Number(params.id)} />;
}
