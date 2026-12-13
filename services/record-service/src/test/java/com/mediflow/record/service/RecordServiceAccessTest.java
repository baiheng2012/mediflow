package com.mediflow.record.service;

import com.mediflow.record.exception.BizException;
import org.junit.jupiter.api.Test;
import org.springframework.http.HttpStatus;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatCode;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

/** 病历访问权限规则（静态方法，纯逻辑测试） */
class RecordServiceAccessTest {

    private static void assertForbidden(Runnable r) {
        assertThatThrownBy(r::run).isInstanceOfSatisfying(BizException.class,
                e -> assertThat(e.getStatus()).isEqualTo(HttpStatus.FORBIDDEN));
    }

    @Test
    void staffCanAccessAnyPatient() {
        assertThatCode(() -> RecordService.checkPatientAccess(5L, 1L, "DOCTOR")).doesNotThrowAnyException();
        assertThatCode(() -> RecordService.checkPatientAccess(5L, 1L, "ADMIN")).doesNotThrowAnyException();
    }

    @Test
    void patientCanAccessOwnDataOnly() {
        assertThatCode(() -> RecordService.checkPatientAccess(5L, 5L, "PATIENT")).doesNotThrowAnyException();
        assertForbidden(() -> RecordService.checkPatientAccess(5L, 6L, "PATIENT"));
    }

    @Test
    void unknownOrMissingRoleIsDenied() {
        assertForbidden(() -> RecordService.checkPatientAccess(5L, 5L, "HACKER"));
        assertForbidden(() -> RecordService.checkPatientAccess(5L, 5L, ""));
    }

    @Test
    void onlyStaffCanWriteRecords() {
        assertThatCode(() -> RecordService.requireStaff("DOCTOR")).doesNotThrowAnyException();
        assertForbidden(() -> RecordService.requireStaff("PATIENT"));
    }
}