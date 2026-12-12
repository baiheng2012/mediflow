package com.mediflow.record.repository;

import com.mediflow.record.entity.OutboxEvent;
import org.springframework.data.jpa.repository.JpaRepository;

import java.util.List;

public interface OutboxEventRepository extends JpaRepository<OutboxEvent, Long> {
    /** 取最早的 50 条未投递事件（按 id 升序，保证先产生的先投递） */
    List<OutboxEvent> findTop50ByPublishedAtIsNullOrderByIdAsc();
}