'use client';

import { Button, Form, Input, Typography, App } from 'antd';
import { LockOutlined, MailOutlined } from '@ant-design/icons';
import { useRouter } from 'next/navigation';
import { useState } from 'react';
import { api, setToken } from '@/lib/api';
import { Logo, BRAND } from '@/lib/brand';

export default function LoginPage() {
  const router = useRouter();
  const { message } = App.useApp();
  const [loading, setLoading] = useState(false);

  const onFinish = async (v: { username: string; password: string }) => {
    setLoading(true);
    try {
      const data = await api.post<{ access_token: string }>('/user/login', v);
      setToken(data.access_token);
      router.replace('/app/pipeline');
    } catch (e) {
      message.error((e as Error).message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="login-wrap">
      <section className="login-hero">
        <Logo size={44} light />
        <div style={{ position: 'relative', zIndex: 1 }}>
          <h1>Mọi dữ liệu kinh doanh, về một nơi.</h1>
          <p>Kết nối Facebook Ads, TikTok Shop, Pancake POS, VietFul và database nội bộ về BigQuery — tự động, theo lịch, an toàn.</p>
        </div>
        <div className="login-points">
          <span><b>BigQuery</b>Kho dữ liệu trung tâm</span>
          <span><b>Tự động</b>Chạy theo lịch</span>
          <span><b>Nhiều shop</b>Chung một dataset</span>
        </div>
      </section>
      <section className="login-form">
        <div className="login-box">
          <Typography.Title level={2} style={{ margin: '0 0 6px', fontWeight: 700 }}>Đăng nhập</Typography.Title>
          <Typography.Paragraph style={{ color: BRAND.muted, marginBottom: 28 }}>Chào mừng trở lại ONE Data Platform.</Typography.Paragraph>
          <Form layout="vertical" onFinish={onFinish} requiredMark={false}>
            <Form.Item name="username" label="Email" rules={[{ required: true, message: 'Nhập email' }]}>
              <Input size="large" prefix={<MailOutlined style={{ color: '#A8A29E' }} />} placeholder="you@onegroup.vn" autoFocus autoComplete="email" />
            </Form.Item>
            <Form.Item name="password" label="Mật khẩu" rules={[{ required: true, message: 'Nhập mật khẩu' }]}>
              <Input.Password size="large" prefix={<LockOutlined style={{ color: '#A8A29E' }} />} placeholder="Nhập mật khẩu" autoComplete="current-password" />
            </Form.Item>
            <Button type="primary" htmlType="submit" size="large" block loading={loading} style={{ height: 46, marginTop: 8 }}>Đăng nhập</Button>
          </Form>
          <div style={{ marginTop: 40, fontSize: 12, color: '#A8A29E' }}>© {new Date().getFullYear()} ONE Group</div>
        </div>
      </section>
    </div>
  );
}
