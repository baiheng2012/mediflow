package com.mediflow.record.repository;

import com.mediflow.record.entity.FhirResourceEntity;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Modifying;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

import java.util.List;

public interface FhirResourceRepository extends JpaRepository<FhirResourceEntity, String> {

    List<FhirResourceEntity> findByRecordId(Long recordId);

    /** 患者全部资源，按时间倒序（时间线） */
    List<FhirResourceEntity> findByPatientIdOrderByEffectiveAtDesc(Long patientId);

    /** 某患者某指标的时间序列，按时间正序（趋势图/特征提取） */
    List<FhirResourceEntity> findByPatientIdAndCodeOrderByEffectiveAtAsc(Long patientId, String code);

    /**
     * 清除某病历下的全部资源（重放消息时先清后写，保证结果与最新一次抽取一致）。
     * 使用批量 JPQL 删除而不是派生的 deleteBy：后者会逐个加载实体，
     * 与随后同 ID 的写入在同一事务里冲突。
     */
    @Modifying(flushAutomatically = true)
    @Query("delete from FhirResourceEntity r where r.recordId = :recordId")
    int purgeByRecordId(@Param("recordId") Long recordId);

    /** 某患者指定类型的全部资源，按时间倒序（同一时间则按病历 id 倒序，保证"最新"是确定的） */
    List<FhirResourceEntity> findByPatientIdAndResourceTypeOrderByEffectiveAtDescRecordIdDesc(
            Long patientId, String resourceType);

}