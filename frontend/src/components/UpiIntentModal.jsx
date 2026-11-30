import { useEffect, useState } from 'react';
import {
  ShieldCheck,
  Smartphone,
  ExternalLink,
  CheckCircle2,
  Lock,
  X,
  AlertTriangle,
  CreditCard,
} from 'lucide-react';
import { api } from '../lib/api';

function loadRazorpayScript() {
  return new Promise((resolve) => {
    if (window.Razorpay) {
      resolve(true);
      return;
    }
    const script = document.createElement('script');
    script.src = 'https://checkout.razorpay.com/v1/checkout.js';
    script.onload = () => resolve(true);
    script.onerror = () => resolve(false);
    document.body.appendChild(script);
  });
}

export default function UpiIntentModal({ token, pendingOrder, onClose, onConfirmed }) {
  const [verifying, setVerifying] = useState(false);
  const [error, setError] = useState('');
  const [selectedApp, setSelectedApp] = useState('Google Pay');

  // Automatically trigger native upi://pay deep link on mobile devices when payment handoff opens
  useEffect(() => {
    if (!pendingOrder?.upi_intent_link) return;
    const isMobile = /Android|iPhone|iPad|iPod/i.test(navigator.userAgent || '');
    if (isMobile) {
      window.location.href = pendingOrder.upi_intent_link;
    }
  }, [pendingOrder]);

  if (!pendingOrder) return null;

  const verifyAndConfirm = async ({ paymentId, signature, utr }) => {
    setError('');
    setVerifying(true);
    try {
      const ticket = await api.verifyPayment(token, {
        booking_id: pendingOrder.booking_id,
        gateway_order_id: pendingOrder.gateway_order_id,
        razorpay_payment_id: paymentId,
        razorpay_signature: signature,
        upi_transaction_ref: utr,
      });
      onConfirmed(ticket);
    } catch (err) {
      setError(err.message || 'Payment verification failed');
    } finally {
      setVerifying(false);
    }
  };

  const handleOpenRazorpayCheckout = async () => {
    setError('');
    const loaded = await loadRazorpayScript();
    if (!loaded || !window.Razorpay) {
      setError('Could not load Razorpay Checkout script. Use the UPI Intent or Sandbox button below.');
      return;
    }
    const options = {
      key: pendingOrder.razorpay_key_id,
      amount: Math.round(Number(pendingOrder.amount) * 100),
      currency: pendingOrder.currency || 'INR',
      name: 'RailVoice AI',
      description: `Train ${pendingOrder.availability?.train_number || ''} (${pendingOrder.availability?.coach_class || ''})`,
      order_id: pendingOrder.gateway_order_id,
      prefill: {
        name: pendingOrder.passenger_name || 'Passenger',
      },
      theme: {
        color: '#F59E0B',
      },
      handler: (response) => {
        verifyAndConfirm({
          paymentId: response.razorpay_payment_id,
          signature: response.razorpay_signature,
          utr: response.razorpay_payment_id,
        });
      },
    };
    const rzp = new window.Razorpay(options);
    rzp.on('payment.failed', (resp) => {
      setError(resp?.error?.description || 'Razorpay payment failed');
    });
    rzp.open();
  };

  const handleCompleteSandboxPayment = () =>
    verifyAndConfirm({
      paymentId: `pay_sim_${pendingOrder.booking_id}`,
      signature: pendingOrder.sandbox_signature_token || 'invalid',
      utr: `UTR${Date.now().toString().slice(-10)}`,
    });

  return (
    <div className="fixed inset-0 z-50 bg-slate-950/85 backdrop-blur-sm flex items-end sm:items-center justify-center p-0 sm:p-4">
      <div className="bg-slate-900 border border-slate-700 rounded-t-3xl sm:rounded-3xl w-full max-w-lg p-6 space-y-5 shadow-2xl max-h-[95vh] overflow-y-auto">
        <div className="flex items-start justify-between">
          <div className="flex items-center gap-2.5">
            <div className="w-10 h-10 rounded-xl bg-emerald-500/15 border border-emerald-500/40 flex items-center justify-center text-emerald-400">
              <ShieldCheck className="w-6 h-6" />
            </div>
            <div>
              <h2 className="text-lg font-extrabold text-white">Secure UPI Intent Handoff</h2>
              <p className="text-xs text-slate-400">
                Order: {pendingOrder.gateway_order_id} ·{' '}
                {pendingOrder.payment_mode === 'razorpay_test' ? 'Razorpay Test Mode' : 'Sandbox UPI'}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-2 rounded-xl text-slate-400 hover:text-white hover:bg-slate-800 cursor-pointer"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Amount & Availability Re-Check Summary */}
        <div className="bg-slate-950 border border-slate-800 rounded-2xl p-4 flex items-center justify-between">
          <div>
            <p className="text-xs text-slate-400 uppercase font-semibold">Payable Fare</p>
            <p className="text-3xl font-black text-amber-400">₹{Number(pendingOrder.amount).toFixed(0)}</p>
            <p className="text-xs text-slate-300 mt-1">
              Passenger: <span className="font-semibold text-white">{pendingOrder.passenger_name}</span>
            </p>
          </div>
          <div className="text-right">
            <span
              className={`inline-block px-3 py-1 rounded-full text-xs font-bold ${
                pendingOrder.availability?.status === 'AVAILABLE'
                  ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/40'
                  : pendingOrder.availability?.status === 'RAC'
                  ? 'bg-amber-500/20 text-amber-300 border border-amber-500/40'
                  : 'bg-rose-500/20 text-rose-300 border border-rose-500/40'
              }`}
            >
              {pendingOrder.availability?.status_label}
            </span>
            <p className="text-xs text-slate-400 mt-2">
              {pendingOrder.availability?.train_number} · {pendingOrder.availability?.coach_class}
            </p>
          </div>
        </div>

        {pendingOrder.availability?.warning_message && (
          <div className="p-3 rounded-2xl bg-amber-950/60 border border-amber-500/50 text-amber-200 text-xs flex gap-2">
            <AlertTriangle className="w-4 h-4 shrink-0 text-amber-400 mt-0.5" />
            <span>{pendingOrder.availability.warning_message}</span>
          </div>
        )}

        {/* RBI / NPCI Compliance Banner */}
        <div className="p-3.5 rounded-2xl bg-sky-950/50 border border-sky-500/40 flex items-start gap-2.5 text-xs text-sky-100">
          <Lock className="w-4 h-4 text-sky-400 shrink-0 mt-0.5" />
          <div>
            <p className="font-bold text-sky-300">RBI & NPCI Compliant Flow</p>
            <p className="text-sky-200/90 mt-0.5">
              RailVoice AI never asks for or listens to your UPI PIN. Enter your PIN privately on your UPI app&apos;s encrypted NPCI pad.
            </p>
          </div>
        </div>

        {/* Native UPI App Launcher */}
        <div className="space-y-2.5">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">
            1. Launch Installed UPI App
          </p>
          <div className="grid grid-cols-4 gap-2">
            {['Google Pay', 'PhonePe', 'Paytm', 'BHIM'].map((appName) => (
              <button
                key={appName}
                type="button"
                onClick={() => setSelectedApp(appName)}
                className={`py-2.5 px-2 rounded-xl border text-xs font-bold transition cursor-pointer ${
                  selectedApp === appName
                    ? 'bg-amber-400/20 border-amber-400 text-amber-300'
                    : 'bg-slate-950 border-slate-800 text-slate-300'
                }`}
              >
                {appName}
              </button>
            ))}
          </div>

          <a
            href={pendingOrder.upi_intent_link}
            className="w-full py-3 rounded-2xl border border-slate-700 bg-slate-800 hover:bg-slate-700 text-white font-bold text-sm flex items-center justify-center gap-2 transition"
          >
            <Smartphone className="w-4 h-4 text-amber-400" />
            Open {selectedApp} via upi://pay Deep Link
            <ExternalLink className="w-4 h-4" />
          </a>
        </div>

        {/* Razorpay Test Mode Checkout + Instant Sandbox Verification */}
        <div className="pt-2 border-t border-slate-800 space-y-2.5">
          {error && (
            <div className="p-3 rounded-xl bg-rose-950/70 border border-rose-500/60 text-rose-200 text-xs">
              {error}
            </div>
          )}

          {pendingOrder.razorpay_key_id && (
            <button
              type="button"
              disabled={verifying}
              onClick={handleOpenRazorpayCheckout}
              className="w-full py-3.5 rounded-2xl bg-amber-400 hover:bg-amber-300 text-slate-950 font-black text-sm flex items-center justify-center gap-2 transition disabled:opacity-60 cursor-pointer"
            >
              <CreditCard className="w-5 h-5" />
              Pay with Razorpay Test Checkout (₹{Number(pendingOrder.amount).toFixed(0)})
            </button>
          )}

          {pendingOrder.sandbox_signature_token && (
            <button
              type="button"
              disabled={verifying}
              onClick={handleCompleteSandboxPayment}
              className="w-full py-3.5 rounded-2xl bg-emerald-500 hover:bg-emerald-400 text-slate-950 font-extrabold text-sm flex items-center justify-center gap-2 transition disabled:opacity-60 cursor-pointer"
            >
              <CheckCircle2 className="w-5 h-5" />
              {verifying
                ? 'Verifying Payment Signature...'
                : `Simulate NPCI PIN Verified (₹${Number(pendingOrder.amount).toFixed(0)})`}
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
