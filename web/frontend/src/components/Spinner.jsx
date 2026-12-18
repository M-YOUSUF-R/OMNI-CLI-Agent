import React from 'react';

/** Small inline busy indicator; decorative because the surrounding control carries the label. */
export default function Spinner({ className = 'h-3.5 w-3.5' }) {
  return (
    <span
      aria-hidden="true"
      className={`inline-block animate-spin rounded-full border-2 border-current border-t-transparent ${className}`}
    />
  );
}
