import { useEffect, useState } from 'react'
import { Input } from './Input'
import { Button } from './Button'
import { formatCurrency } from '../utils/format'

const OFFER_STEP = 5

function roundThebe(value: number): number {
  return Math.round(value * 100) / 100
}

export function FareOfferPicker({
  recommended,
  options,
  selected,
  onChange,
  disabled = false,
  caption,
}: {
  recommended: number
  options: number[]
  selected: number
  onChange: (amount: number) => void
  disabled?: boolean
  caption?: string
}) {
  const [customValue, setCustomValue] = useState(
    selected > 0 ? String(selected) : '',
  )

  useEffect(() => {
  if (selected > 0) {
    setCustomValue(String(selected))
  }
}, [selected])

  function selectOffer(amount: number) {
    const rounded = roundThebe(amount)
    setCustomValue(rounded > 0 ? String(rounded) : '')
    onChange(rounded)
  }

  function updateCustomOffer(value: string) {
  setCustomValue(value)

  if (value === '') {
    onChange(0)
    return
  }

  if (!/^\d+(\.\d{0,2})?$/.test(value) || value.endsWith('.')) {
    onChange(0)
    return
  }

  const amount = Number(value)

  if (Number.isFinite(amount) && amount > 0) {
    onChange(roundThebe(amount))
  } else {
    onChange(0)
  }
}

  const amounts = Array.from(new Set([...options, selected]))
    .map(roundThebe)
    .filter((amount) => amount > 0)
    .sort((a, b) => a - b)

  return (
    <div className="fare-picker">
      <p className="eyebrow">Your offer</p>

      <div className="chip-row">
        {amounts.map((amount) => (
          <Button
            key={amount}
            variant={amount === selected ? 'primary' : 'ghost'}
            disabled={disabled}
            onClick={() => selectOffer(amount)}
          >
            {formatCurrency(amount)}
            {amount === roundThebe(recommended) ? ' · recommended' : ''}
          </Button>
        ))}

        <Button
          variant="ghost"
          disabled={disabled}
          onClick={() => selectOffer(selected + OFFER_STEP)}
        >
          Offer {formatCurrency(roundThebe(selected + OFFER_STEP))}
        </Button>
      </div>

      <Input
        label="Enter your own fare (P)"
        type="text"
        inputMode="decimal"
        value={customValue}
        placeholder="Enter any amount"
        disabled={disabled}
        onChange={(event) => updateCustomOffer(event.target.value)}
        hint="Any positive amount is allowed. No fixed minimum or maximum."
      />

      <p className="muted">
        {caption ??
          'Choose the recommended fare, increase it, or enter your own offer. Cash only.'}
      </p>
    </div>
  )
}