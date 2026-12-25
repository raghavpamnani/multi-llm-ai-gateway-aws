"""Deterministic routing and process-local accounting; no prompt storage."""
import json
import math
import os
from threading import Lock
from time import perf_counter
from uuid import uuid4
from fastapi import HTTPException


class Router:
    def __init__(self, registry, prices=None, order=None, telemetry=None):
        from .telemetry import Telemetry
        self.telemetry = telemetry if telemetry is not None else Telemetry(enabled=False)
        self.registry = registry
        self.prices = prices if prices is not None else json.loads(os.getenv('MODEL_PRICING_JSON', '{}'))
        for model, rates in self.prices.items():
            if not isinstance(rates, dict) or set(rates) != {'input', 'output'} or any(isinstance(v, bool) or not isinstance(v, (float, int)) or not math.isfinite(v) or v < 0 for v in rates.values()):
                raise ValueError('Pricing requires finite nonnegative input/output USD per million token rates')
        self.order = order if order is not None else [m.strip() for m in os.getenv('ROUTING_MODEL_ORDER', '').split(',') if m.strip()]
        self.lock = Lock()
        self.totals = dict(requests=0, attempts=0, successful_attempts=0, failed_attempts=0,
                           input_tokens=0, output_tokens=0, known_estimated_cost_usd=0.0, unknown_cost_attempts=0)

    def models(self):
        return self.registry.models()

    def estimate(self, model, inputs, outputs):
        if model == 'mock-echo':
            return 0.0
        price = self.prices.get(model)
        return None if price is None else (inputs * price['input'] + outputs * price['output']) / 1_000_000

    def metrics(self):
        with self.lock:
            return {**self.totals, 'scope': 'process-local; resets on restart; excludes mock units',
                    'cost_basis': 'configured standard token rates; unknown attempts may have incurred charges'}

    def candidates(self, request):
        enabled = {m.id: m.provider for m in self.models()}
        live = [m for m in enabled if enabled[m] != 'mock']
        ordered = [m for m in self.order if m in live] + [m for m in live if m not in self.order]
        if request.model == 'auto':
            if request.routing_policy == 'lowest_cost':
                # UTF-8 byte count is a conservative ranking heuristic, not a tokenizer or budget guarantee.
                units = sum(len(m.content.encode('utf-8')) for m in request.messages)
                ordered = [m for m in ordered if m in self.prices]
                ordered.sort(key=lambda m: self.estimate(m, units, request.max_output_tokens))
            if not ordered:
                raise HTTPException(503, detail={'code': 'no_routing_candidates', 'message': 'Enable live models and pricing for the selected policy'})
            primary = ordered[0]
        else:
            if request.model not in enabled:
                raise HTTPException(404, detail={'code': 'model_not_found', 'message': 'Model is not enabled'})
            primary = request.model
        # Never silently substitute a mock response for paid inference.
        fallback = next((m for m in ordered if enabled[m] != enabled[primary]), None)
        return [primary] + ([fallback] if request.allow_fallback and enabled[primary] != 'mock' and fallback else [])

    def chat(self, request):
        candidates = self.candidates(request)
        route_id = str(uuid4())
        attempts = []
        with self.lock:
            self.totals['requests'] += 1
        for attempt_index, model in enumerate(candidates):
            start = perf_counter()
            result = None
            error = None
            provider = next((m.provider for m in self.models() if m.id == model), 'unknown')
            with self.telemetry.span('model.attempt', {'gateway.provider':provider, 'gateway.fallback':attempt_index>0}):
                try:
                    result = self.registry.chat(request.model_copy(update={'model': model}))
                except HTTPException as exc:
                    error = exc
                except Exception:
                    self.telemetry.attempt(provider,round((perf_counter()-start)*1000),None,None,True,attempt_index>0)
                    raise
                latency = round((perf_counter() - start) * 1000)
                from .main import Usage
                reported = error.detail.get("usage") if error and isinstance(error.detail, dict) else None
                usage = result.usage if result else Usage.model_validate(reported) if reported else None
                cost = self.estimate(model, usage.input_tokens, usage.output_tokens) if usage else None
                self.telemetry.attempt(provider,latency,usage,cost,error is not None,attempt_index>0)
            attempt = dict(model=model, status='success' if result else 'error', latency_ms=latency,
                           usage=usage.model_dump() if usage else None, estimated_cost_usd=cost,
                           error_code=error.detail.get('code', 'provider_error') if error and isinstance(error.detail, dict) else None)
            attempts.append(attempt)
            with self.lock:
                self.totals['attempts'] += 1
                self.totals['successful_attempts' if result else 'failed_attempts'] += 1
                if usage and usage.measurement == 'provider_tokens':
                    self.totals['input_tokens'] += usage.input_tokens
                    self.totals['output_tokens'] += usage.output_tokens
                if cost is None:
                    self.totals['unknown_cost_attempts'] += 1
                else:
                    self.totals['known_estimated_cost_usd'] += cost
            known_cost = sum(a['estimated_cost_usd'] or 0 for a in attempts)
            if result:
                result.request_id = route_id
                result.estimated_cost_usd = cost
                result.routing = dict(policy=request.routing_policy if request.model == 'auto' else 'explicit',
                                      requested_model=request.model, selected_model=model,
                                      fallback_used=len(attempts) > 1, attempts=attempts,
                                      known_estimated_cost_usd=known_cost,
                                      cost_complete=all(a['estimated_cost_usd'] is not None for a in attempts))
                return result
            # Only transient errors can trigger a single cross-provider fallback.
            if error.status_code not in {429, 503, 504} and attempt['error_code'] != 'provider_unavailable':
                break
        raise HTTPException(error.status_code, detail={'code': 'routing_failed', 'message': 'Provider request failed; inspect attempt codes and server configuration',
            'request_id': route_id, 'attempts': attempts, 'known_estimated_cost_usd': sum(a['estimated_cost_usd'] or 0 for a in attempts), 'cost_complete': False})
