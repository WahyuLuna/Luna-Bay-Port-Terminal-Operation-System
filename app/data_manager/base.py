from app.extensions import db


class BaseDataManager:
    """Base class untuk semua data manager."""

    @staticmethod
    def paginate(query, page=1, per_page=20):
        return query.paginate(page=page, per_page=per_page, error_out=False)

    @staticmethod
    def to_dict(model_instance, fields=None):
        if fields:
            return {f: getattr(model_instance, f) for f in fields}
        return {c.name: getattr(model_instance, c.name)
                for c in model_instance.__table__.columns}

    @staticmethod
    def bulk_to_dict(instances, fields=None):
        return [BaseDataManager.to_dict(i, fields) for i in instances]

    @staticmethod
    def commit():
        db.session.commit()

    @staticmethod
    def rollback():
        db.session.rollback()

    @staticmethod
    def add(instance):
        db.session.add(instance)

    @staticmethod
    def delete(instance):
        db.session.delete(instance)
