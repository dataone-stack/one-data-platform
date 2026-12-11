'use client';

import { Collapse, DatePicker, Form, Input, InputNumber, Radio, Select, Switch } from 'antd';
import type { FormField } from '@/lib/types';

const opt = (o: string | [string | number, string]) => (Array.isArray(o) ? { value: o[0], label: o[1] } : { value: o, label: o });

/** Render one schema field. `namePrefix` nests values, e.g. ['config'] or ['source_config']. */
export function SchemaField({ f, namePrefix, dynamicOptions, applyDefault = true }: {
  f: FormField; namePrefix: string[]; dynamicOptions?: Record<string, { value: string; label: string }[]>;
  /** false when the parent Form supplies defaults through `initialValues` (Field initialValue would win over it). */
  applyDefault?: boolean;
}) {
  const options = f.options_from ? dynamicOptions?.[f.options_from] ?? [] : (f.options ?? []).map(opt);
  let input: React.ReactNode;
  switch (f.type) {
    case 'password': input = <Input.Password placeholder={f.placeholder} autoComplete="new-password" />; break;
    case 'textarea': input = <Input.TextArea rows={f.secret ? 8 : 3} placeholder={f.placeholder} />; break;
    case 'code': input = <Input.TextArea rows={10} style={{ fontFamily: 'ui-monospace, monospace' }} placeholder={f.placeholder} />; break;
    case 'number': input = <InputNumber style={{ width: 160 }} />; break;
    case 'switch': input = <Switch />; break;
    case 'date': input = <DatePicker />; break;
    case 'radio': input = <Radio.Group options={options} />; break;
    case 'select': input = <Select options={options} allowClear showSearch placeholder={f.placeholder} />; break;
    case 'multiselect': input = <Select mode="multiple" options={options} allowClear placeholder={f.placeholder} />; break;
    default: input = <Input placeholder={f.placeholder} />;
  }
  const field = (
    <Form.Item key={f.key} name={[...namePrefix, f.key]} label={f.label} extra={f.help} required={f.required}
      rules={f.required ? [{ required: true, message: `${f.label} is required` }] : undefined}
      valuePropName={f.type === 'switch' ? 'checked' : 'value'} initialValue={applyDefault ? f.default : undefined}>
      {input}
    </Form.Item>
  );
  if (!f.show_if) return field;
  // Conditional field: only shown when sibling values match.
  return (
    <Form.Item noStyle shouldUpdate key={f.key}>
      {({ getFieldValue }) =>
        Object.entries(f.show_if!).every(([k, v]) => getFieldValue([...namePrefix, k]) === v) ? field : null}
    </Form.Item>
  );
}

/** Render a list of schema fields, putting `group: "advanced"` ones in a collapsed panel. */
export function DynamicFields({ fields, namePrefix, dynamicOptions }: {
  fields: FormField[]; namePrefix: string[]; dynamicOptions?: Record<string, { value: string; label: string }[]>;
}) {
  const main = fields.filter((f) => f.group !== 'advanced');
  const advanced = fields.filter((f) => f.group === 'advanced');
  return (
    <>
      {main.map((f) => <SchemaField key={f.key} f={f} namePrefix={namePrefix} dynamicOptions={dynamicOptions} />)}
      {advanced.length > 0 && (
        <Collapse ghost style={{ marginBottom: 16, marginLeft: -16 }} items={[{
          key: 'adv', label: 'Advanced settings', forceRender: true,
          children: advanced.map((f) => <SchemaField key={f.key} f={f} namePrefix={namePrefix} />),
        }]} />
      )}
    </>
  );
}
