import { Component, type ErrorInfo, type ReactNode } from "react";

import { LoadError } from "./State";

/** Keeps the rest of the page alive when one part of it stops with an error. */
export class ErrorBoundary extends Component<{ text: string; children: ReactNode }, { failed: boolean }> {
  override state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }
  override componentDidCatch(error: Error, info: ErrorInfo) {
    console.error(error, info.componentStack);
  }
  override render() {
    if (!this.state.failed) return this.props.children;
    return <LoadError error={new Error(this.props.text)} onRetry={() => this.setState({ failed: false })} />;
  }
}
