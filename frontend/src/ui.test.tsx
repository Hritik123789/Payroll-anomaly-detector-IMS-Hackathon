import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { Badge, Heading, Pagination, money } from './ui';
import { expressionText } from './Rules';

afterEach(cleanup);

describe('Payroll interface', () => {
  it('formats Indian currency and missing values', () => {
    expect(money('120000')).toMatch(/₹\s*1,20,000/);
    expect(money(null)).toBe('—');
  });

  it('renders the heading and severity for assistive queries', () => {
    render(<><Heading title="Anomaly Explorer" description="Review payroll findings"/><Badge value="critical" dot/></>);
    expect(screen.getByRole('heading', { name: 'Anomaly Explorer' })).toBeTruthy();
    expect(screen.getByText('Critical')).toBeTruthy();
  });

  it('paginates and disables the initial previous action', () => {
    const navigate = vi.fn();
    render(<Pagination page={1} total={31} size={15} setPage={navigate}/>);
    expect((screen.getByRole('button', { name: 'Previous page' }) as HTMLButtonElement).disabled).toBe(true);
    fireEvent.click(screen.getByRole('button', { name: 'Next page' }));
    expect(navigate).toHaveBeenCalledWith(2);
  });

  it('previews nested rule expressions in plain language', () => {
    const preview = expressionText({ op: 'and', args: [{ op: 'eq', args: [{ field: 'department' }, { value: 'Operations' }] },
      { op: 'gt', args: [{ field: 'overtime_hours' }, { value: 60 }] }] });
    expect(preview).toBe('(Department equals Operations AND Overtime Hours is greater than 60)');
  });
});
