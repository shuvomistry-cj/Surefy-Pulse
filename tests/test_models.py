from app.models import MasterContact, PincodeLookup, UploadJob


def test_master_contact_schema_contract():
    columns = MasterContact.__table__.columns
    expected = {
        "mobileNumber",
        "countryCode",
        "carrierName",
        "email",
        "fullName",
        "firstName",
        "middleName",
        "lastName",
        "gender",
        "title",
        "profilePicture",
        "dateOfBirth",
        "status",
        "profileType",
        "tag",
        "badges",
        "fullAddress",
        "street",
        "houseNo",
        "postalCode",
        "locality",
        "taluka",
        "district",
        "city",
        "state",
        "country",
        "addressType",
        "website",
        "facebook",
        "twitter",
        "currentSalary",
        "totalExperience",
        "currentCompany",
        "currentDesignation",
        "currentIndustry",
        "previousCompany",
        "previousDesignation",
        "createdAt",
        "updatedAt",
    }
    assert expected <= set(columns.keys())
    assert not columns["mobileNumber"].nullable
    assert not columns["countryCode"].nullable
    assert not columns["tag"].nullable
    assert not columns["fullAddress"].nullable

    indexes = {index.name: index for index in MasterContact.__table__.indexes}
    assert indexes["uq_master_contacts_mobile_number"].unique
    assert {column.name for column in indexes["uq_master_contacts_mobile_number"].columns} == {
        "mobileNumber"
    }


def test_pincode_keeps_multiple_localities_per_code():
    assert not PincodeLookup.__table__.columns["pincode"].unique
    index = next(index for index in PincodeLookup.__table__.indexes if index.name == "ix_pincode_lookup_pincode")
    assert not index.unique


def test_worker_count_is_constrained():
    constraints = {constraint.name for constraint in UploadJob.__table__.constraints}
    assert "ck_upload_jobs_worker_count" in constraints
