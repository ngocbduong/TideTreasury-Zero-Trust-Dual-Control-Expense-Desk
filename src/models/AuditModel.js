// Model for Tamper-Evident Hash-Chained Audit Ledger

export class AuditModel {
  static createEntry({ id, actor, action, details, hash, verified = true }) {
    return {
      id: id || `AUDIT-${Date.now().toString().slice(-4)}`,
      timestamp: new Date().toISOString(),
      actor,
      action,
      details,
      hash,
      verified,
    };
  }
}
