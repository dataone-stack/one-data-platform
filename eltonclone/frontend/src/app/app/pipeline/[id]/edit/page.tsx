import PipelineForm from '@/components/pipeline/PipelineForm';

export default function Page({ params }: { params: { id: string } }) {
  return <PipelineForm mode="edit" id={Number(params.id)} />;
}
