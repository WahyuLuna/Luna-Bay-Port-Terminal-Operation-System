from datetime import datetime, timedelta
from app.models.operation import Operation
from app.data_manager.base import BaseDataManager


class OperationData(BaseDataManager):

    @staticmethod
    def get_recent(limit=10):
        return Operation.query.order_by(Operation.created_at.desc()).limit(limit).all()

    @staticmethod
    def get_by_id(operation_id):
        return Operation.query.get(operation_id)

    @staticmethod
    def get_by_container(container_id):
        """Get all operations for a specific container, newest first."""
        return Operation.query.filter_by(container_id=container_id).order_by(
            Operation.created_at.desc()
        ).all()

    @staticmethod
    def get_recent_by_type(operation_type, limit=10):
        """Get recent operations of a specific type."""
        return Operation.query.filter_by(operation_type=operation_type).order_by(
            Operation.created_at.desc()
        ).limit(limit).all()

    @staticmethod
    def get_today_count(operation_type=None):
        """Count operations created today."""
        today_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
        query = Operation.query.filter(Operation.created_at >= today_start)
        if operation_type:
            query = query.filter_by(operation_type=operation_type)
        return query.count()

    @staticmethod
    def get_pending_operations():
        """Get all pending/in-progress operations for operator work orders."""
        return Operation.query.filter(
            Operation.status.in_(['PENDING', 'IN_PROGRESS'])
        ).order_by(Operation.created_at.asc()).all()

    @staticmethod
    def get_recent_completed(limit=10):
        """Get recently completed operations."""
        return Operation.query.filter_by(status='COMPLETED').order_by(
            Operation.completed_at.desc()
        ).limit(limit).all()
