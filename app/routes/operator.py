import logging
from datetime import datetime
from flask import Blueprint, render_template, redirect, url_for, flash
from flask_login import login_required, current_user
from app.services.auth_service import role_required
from app.data_manager.operation_data import OperationData
from app.data_manager.audit_data import AuditData
from app.extensions import db

logger = logging.getLogger(__name__)

operator_bp = Blueprint('operator', __name__)


@operator_bp.route('/operator/work-orders')
@login_required
@role_required(['SA', 'OP'])
def work_orders():
    pending_ops = OperationData.get_pending_operations()
    completed_ops = OperationData.get_recent_completed(limit=10)
    return render_template('operator/work_order.html',
                           pending_ops=pending_ops,
                           completed_ops=completed_ops)


@operator_bp.route('/operator/work-orders/<int:id>')
@login_required
@role_required(['SA', 'OP'])
def work_order_detail(id):
    operation = OperationData.get_by_id(id)
    if not operation:
        flash('Work order tidak ditemukan.', 'danger')
        return redirect(url_for('operator.work_orders'))
    return render_template('operator/work_order_detail.html', operation=operation)


@operator_bp.route('/operator/work-orders/<int:id>/complete', methods=['POST'])
@login_required
@role_required(['SA', 'OP'])
def complete_work_order(id):
    operation = OperationData.get_by_id(id)
    if not operation:
        flash('Work order tidak ditemukan.', 'danger')
        return redirect(url_for('operator.work_orders'))

    if operation.status == 'COMPLETED':
        flash('Work order ini sudah selesai sebelumnya.', 'warning')
        return redirect(url_for('operator.work_orders'))

    if operation.status == 'CANCELLED':
        flash('Work order ini sudah dibatalkan dan tidak bisa diselesaikan.', 'warning')
        return redirect(url_for('operator.work_orders'))

    try:
        old_status = operation.status

        # Update status PENDING/IN_PROGRESS -> COMPLETED
        operation.status = 'COMPLETED'
        operation.completed_at = datetime.utcnow()
        operation.operator_id = current_user.id

        # Audit log
        AuditData.log(
            user_id=current_user.id,
            action='UPDATE',
            table_name='operations',
            record_id=operation.id,
            old_values={'status': old_status},
            new_values={
                'status': 'COMPLETED',
                'completed_at': str(operation.completed_at),
                'operator_id': current_user.id,
            },
        )
        db.session.commit()

        flash(
            f'Work order #{id} ({operation.type_label}) berhasil diselesaikan.',
            'success'
        )

    except Exception as e:
        db.session.rollback()
        logger.error(f"Complete work order #{id} error: {e}", exc_info=True)
        flash('Terjadi kesalahan sistem. Silakan hubungi administrator.', 'danger')

    return redirect(url_for('operator.work_orders'))
