import DatasourceForm from '@/components/datasource/DatasourceForm';

export default function Page({ params }: { params: { id: string } }) {
  return <DatasourceForm isDestination={true} id={Number(params.id)} />;
}
