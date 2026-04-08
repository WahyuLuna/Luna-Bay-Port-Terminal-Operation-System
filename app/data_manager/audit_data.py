from app.models.audit import AuditLog
from app.data_manager.base import BaseDataManager
from app.extensions import db
from datetime import datetime


class AuditData(BaseDataManager):

    @staticmethod
    def log(user_id, action, table_name, record_id=None,
            old_values=None, new_values=None, ip_address=None, user_agent=None):
        entry = AuditLog(
            user_id=user_id,
            action=action,
            table_name=table_name,
            record_id=record_id,
            old_values=old_values,
            new_values=new_values,
            ip_address=ip_address,
            user_agent=user_agent
        )
        db.session.add(entry)
        db.session.flush()
        return entry

    @staticmethod
    def get_all(page=1, per_page=30, user_id=None, action=None,
                table_name=None, date_from=None, date_to=None):
        """Ambil audit logs dengan filter + pagination."""
        from app.models.user import User
        query = AuditLog.query

        if user_id:
            query = query.filter(AuditLog.user_id == user_id)
        if action:
            query = query.filter(AuditLog.action == action)
        if table_name:
            query = query.filter(AuditLog.table_name.ilike(f'%{table_name}%'))
        if date_from:
            query = query.filter(AuditLog.created_at >= date_from)
        if date_to:
            end = datetime.combine(date_to, datetime.max.time())
            query = query.filter(AuditLog.created_at <= end)

        query = query.order_by(AuditLog.created_at.desc())
        return query.paginate(page=page, per_page=per_page, error_out=False)

    @staticmethod
    def get_by_record(table_name, record_id):
        return AuditLog.query.filter_by(
            table_name=table_name, record_id=record_id
        ).order_by(AuditLog.created_at.desc()).all()

    @staticmethod
    def get_recent(limit=50):
        return AuditLog.query.order_by(AuditLog.created_at.desc()).limit(limit).all()
