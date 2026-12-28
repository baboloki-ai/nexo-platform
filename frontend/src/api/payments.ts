import type { Payment, PaymentCheckoutResponse } from '../types/payment'
import { apiRequest } from './client'

export function confirmCashPayment(paymentId: number): Promise<Payment> {
  return apiRequest<Payment>(`/payments/${paymentId}/confirm-cash`, {
    method: 'POST',
  })
}

export function createDpoCheckout(
  paymentId: number,
): Promise<PaymentCheckoutResponse> {
  return apiRequest<PaymentCheckoutResponse>(`/payments/${paymentId}/checkout`, {
    method: 'POST',
  })
}
