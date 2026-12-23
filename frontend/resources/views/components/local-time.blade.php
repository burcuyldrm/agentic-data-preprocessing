@props(['value' => null])
{{-- Backend timestamps are UTC; the browser shows them in its own time zone, as on the workspace screen. --}}
@if($value)
<time x-data x-text="adi.datetime(@js($value))" {{ $attributes }}>{{ $value }} UTC</time>
@else
—
@endif
